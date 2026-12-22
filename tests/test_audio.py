import numpy as np
import pytest

from karaoke.audio.devices import DeviceInfo, make_test_tone, mic_inputs, same_cable
from karaoke.audio.effects import MicProcessor
from karaoke.audio.mic_engine import DriftBuffer, Mic, MicEngine

SR = 48000


def sine(n=4800, amp=0.5):
    return (amp * np.sin(2 * np.pi * 440 * np.arange(n) / SR)).astype(np.float32)[:, None]


def run(proc, block, times=5):
    for _ in range(times):
        out = proc.process(block)
    return out


def test_muted_is_silent_after_ramp():
    p = MicProcessor(SR, volume=1.0, reverb=0.0, muted=True)
    assert np.abs(run(p, sine())).max() < 1e-4


def test_unmute_has_no_click():
    p = MicProcessor(SR, volume=0.8, reverb=0.0, muted=True)
    run(p, sine(), 2)
    p.set_muted(False)
    out = p.process(sine())
    assert abs(out[0, 0]) < 0.05  # parte dal silenzio, sale gradualmente
    assert np.abs(run(p, sine())).max() > 0.2


def test_volume_scales():
    lo = np.abs(run(MicProcessor(SR, volume=0.2, reverb=0.0), sine())).max()
    hi = np.abs(run(MicProcessor(SR, volume=0.8, reverb=0.0), sine())).max()
    assert hi > lo * 2


def test_limiter_caps_output():
    p = MicProcessor(SR, volume=1.0, reverb=0.0)
    out = run(p, sine(amp=1.0) * 4.0, 10)
    assert np.abs(out).max() <= 1.0


def test_reverb_adds_tail():
    block = np.zeros((4800, 1), np.float32)
    block[:100] = 0.5
    dry = MicProcessor(SR, 1.0, 0.0)
    wet = MicProcessor(SR, 1.0, 1.0)
    dry.process(block), wet.process(block)
    silence = np.zeros_like(block)
    assert np.abs(dry.process(silence)).max() < 1e-4
    assert np.abs(wet.process(silence)).max() > 1e-4


def test_shape_preserved_stereo():
    out = MicProcessor(SR).process(np.zeros((256, 2), np.float32))
    assert out.shape == (256, 2) and out.dtype == np.float32


def mix(eng, blocks, times=5):
    out = np.zeros((4800, 2), np.float32)
    for _ in range(times):
        eng.process_block(blocks, out)
    return out


def test_engine_mixes_channels_and_devices_to_stereo():
    two = np.hstack([np.zeros((4800, 1), np.float32), sine()])
    for mics, blocks in (([Mic(0, 1)], {0: two}), ([Mic(0, 0), Mic(5, 0)], {0: two, 5: sine()})):
        out = mix(MicEngine(mics, 1, sample_rate=SR, volume=1.0, reverb=0.0), blocks)
        assert np.abs(out[:, 0]).max() > 0.1 and np.allclose(out[:, 0], out[:, 1])
    assert np.abs(mix(MicEngine([Mic(0, 0)], 1, sample_rate=SR, reverb=0.0), {0: two})).max() < 1e-4


def test_engine_rejects_more_than_four_mics():
    with pytest.raises(ValueError):
        MicEngine([Mic(0)] * 5, 1, sample_rate=SR)


def test_each_mic_has_its_volume_and_mute():
    eng = MicEngine([Mic(0), Mic(1, volume=0.5)], 1, sample_rate=SR, volume=0.6, reverb=0.0)
    assert [p.volume for p in eng.processors] == [0.6, 0.3]
    eng.set_volume(0.8)
    eng.set_mic(1, 0.25, True)
    assert [(p.volume, p.muted) for p in eng.processors] == [(0.8, False), (0.2, True)]
    assert np.abs(mix(eng, {1: sine()})).max() < 1e-4  # muto solo il secondo
    assert np.abs(mix(eng, {0: sine()})).max() > 0.1
    eng.set_muted(True)
    assert all(p.muted for p in eng.processors)
    eng.set_muted(False)
    assert [p.muted for p in eng.processors] == [False, True]  # il muto generale non cancella quello del singolo


def test_four_loud_mics_do_not_clip():
    eng = MicEngine([Mic(i) for i in range(4)], 9, sample_rate=SR, volume=1.0, reverb=0.0)
    assert np.abs(mix(eng, {i: sine(amp=1.0) for i in range(4)})).max() <= 1.0


@pytest.mark.parametrize("rate", [1 - 3e-4, 1, 1 + 3e-4])
def test_buffer_follows_a_clock_that_drifts(rate):
    """Dieci minuti con un microfono più lento o più veloce dell'uscita: mai un buco, ritardo sempre piccolo."""
    b, sent = DriftBuffer(1, SR), 0
    worst = 0
    for i in range(60_000):
        n = int((i + 1) * 480 * rate) - sent
        sent += n
        b.write(np.ones((n, 1), np.float32))
        out = b.read(480)
        assert out.shape == (480, 1)
        if i > 10:
            assert out.min() > 0.99
            worst = max(worst, len(b._buf))
    assert worst < SR * 0.04


def test_buffer_adapts_to_a_mic_that_delivers_in_bursts():
    b, holes = DriftBuffer(1, SR), []
    for i in range(3000):
        if i % 3 == 2:  # tre blocchi insieme ogni 30 ms
            b.write(np.ones((1440, 1), np.float32))
        holes.append(not b.read(480).any())
    assert not any(holes[300:]) and len(b._buf) < SR * 0.08


def test_buffer_drops_a_long_delay():
    b = DriftBuffer(1, SR)
    b.write(np.ones((1200, 1), np.float32))
    b.read(480)
    b.write(np.ones((3200, 1), np.float32))
    for _ in range(300):  # 3 secondi
        b.write(np.ones((480, 1), np.float32))
        assert b.read(480).min() > 0.99
    assert len(b._buf) < SR * 0.03


def test_buffer_recovers_after_a_stall():
    b = DriftBuffer(1, SR)
    for _ in range(100):
        b.write(np.ones((480, 1), np.float32))
    assert len(b._buf) <= b.limit
    for _ in range(10):
        b.write(np.ones((480, 1), np.float32))
        out = b.read(480)
    assert out.min() == 1.0
    for _ in range(10):
        out = b.read(480)
    assert not out.any()  # microfono fermo: silenzio


class FakeStream:
    def __init__(self, log, device, bad):
        if device in bad:
            raise RuntimeError("scollegato")
        self.device, self.active = device, False
        log.append(self)

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def close(self):
        self.closed = True


def test_missing_device_does_not_stop_the_others(monkeypatch):
    import karaoke.audio.mic_engine as me
    log, bad = [], {0, 3}
    monkeypatch.setattr(me.sd, "query_devices", lambda d=None, k=None: {"default_samplerate": 44100.0,
                                                                         "max_input_channels": 2})
    monkeypatch.setattr(me.sd, "Stream", lambda **k: FakeStream(log, k["device"][0], bad))
    monkeypatch.setattr(me.sd, "InputStream", lambda **k: FakeStream(log, k["device"], bad))
    eng = MicEngine([Mic(0), Mic(1), Mic(2), Mic(3)], 9, sample_rate=SR)
    eng.start()
    assert [s.device for s in log] == [1, 2] and eng.failed == {0, 3} and not eng.lost
    log[1].active = False  # scollegato mentre si canta
    assert eng.lost
    eng.stop()
    assert all(s.closed for s in log) and not eng.running
    bad |= {1, 2}
    with pytest.raises(RuntimeError):
        eng.start()


def test_mic_names_survive_twins_and_channels():
    devs = [DeviceInfo(3, "USB", 1, 0, SR), DeviceInfo(7, "USB", 1, 0, SR), DeviceInfo(8, "Scheda", 2, 0, SR)]
    assert mic_inputs(devs) == {"USB": (3, 0), "USB #2": (7, 0), "Scheda · ch 1": (8, 0), "Scheda · ch 2": (8, 1)}


def test_test_tone():
    t = make_test_tone(SR, 0.5)
    assert len(t) == SR // 2 and abs(t[0]) < 0.01 and np.abs(t).max() <= 0.2


def noise(n, amp, seed=0):
    return (amp * np.random.default_rng(seed).standard_normal(n)).astype(np.float32)[:, None]


def test_gate_silences_quiet_noise_but_passes_voice():
    p = MicProcessor(SR, 1.0, 0.0, gate=0.5)
    hiss = run(p, noise(4800, 0.0004), 10)
    assert np.abs(hiss).max() < 0.002
    voice = run(p, sine(amp=0.5), 10)
    assert np.abs(voice).max() > 0.3


def test_gate_off_passes_quiet_noise():
    p = MicProcessor(SR, 1.0, 0.0, gate=0.0)
    assert np.abs(run(p, noise(4800, 0.0004), 10)).max() > 0.002


def held_note(f0, seconds, level=0.25):
    """Una nota tenuta e ferma, come la canta una voce: una fila di armoniche con le più forti intorno a 700 e 1200 Hz."""
    t = np.arange(int(seconds * SR)) / SR
    x = sum((1 / k + 1 / (1 + ((k * f0 - 700) / 90) ** 2) + 0.6 / (1 + ((k * f0 - 1200) / 110) ** 2)) * np.sin(2 * np.pi * k * f0 * t)
            for k in range(1, 20))
    return (level * x / np.abs(x).max()).astype(np.float32)


def in_a_room(p, voice, n=480):
    """Il microfono sente la voce e, 10 ms dopo, quello che esce dalle casse: la stanza rinforza i 2500 Hz, e senza filtro fischia.
    Ritorna l'uscita e quanti tagli erano accesi a ogni blocco."""
    t = np.arange(960) / SR
    h = np.exp(-t / 0.003) * np.sin(2 * np.pi * 2500 * t)
    h *= 0.8 / np.abs(np.fft.rfft(h, 1 << 15)).max()
    back, out, lit = np.zeros(n + len(h)), [], []
    for i in range(0, len(voice) - n + 1, n):
        y = p.process(np.clip(voice[i:i + n] + back[:n], -1, 1).astype(np.float32)[:, None])[:, 0]
        back = np.concatenate([back[n:], np.zeros(n)])
        back[:n + len(h) - 1] += np.convolve(y, h)
        out.append(y)
        lit.append(sum(1 for f in p._fb._freqs if f))
    return np.concatenate(out), lit


def howl_at_2500(x):
    spec = np.abs(np.fft.rfft(x[-SR // 2:] * np.hanning(SR // 2))) / SR * 8
    return spec[2500 // 2 - 60:2500 // 2 + 60].max()


def test_howl_from_the_speakers_is_cut_and_the_cut_does_not_stay_forever():
    hiss = (1e-3 * np.random.default_rng(1).standard_normal(SR * 3)).astype(np.float32)
    assert howl_at_2500(in_a_room(MicProcessor(SR, 1.0, 0.0), hiss)[0]) > 0.2
    p = MicProcessor(SR, 1.0, 0.0, feedback=True)
    out, lit = in_a_room(p, hiss)
    assert howl_at_2500(out) < 0.01 and lit[-1] == 1
    for _ in range(12 * SR // 4800):
        p.process(np.zeros((4800, 1), np.float32))
    assert not any(p._fb._freqs) and all(f.gain_db == 0 for f in p._fb.filters)


def test_howl_under_a_voice_is_cut():
    p = MicProcessor(SR, 1.0, 0.0, feedback=True)
    voice = np.concatenate([held_note(f0, 1.5, 0.05) for f0 in (262, 330, 294)])
    assert howl_at_2500(in_a_room(MicProcessor(SR, 1.0, 0.0), voice)[0]) > 0.2
    assert howl_at_2500(in_a_room(p, voice)[0]) < 0.02


@pytest.mark.parametrize("f0", [262, 440, 660])
def test_a_held_note_is_not_a_howl(f0):
    """Prima la nota restava tagliata di 24 dB per sempre: adesso solo per l'attimo che serve a capire che non è un fischio."""
    p, cut = MicProcessor(SR, 1.0, 0.0, feedback=True), 0
    note = held_note(f0, 3)
    for i in range(0, len(note) - 479, 480):
        p.process(note[i:i + 480, None])
        cut += any(p._fb._freqs)
    assert cut * 0.01 < 0.4 and not any(p._fb._freqs)


def test_feedback_leaves_normal_voice_range_alone():
    p = MicProcessor(SR, 1.0, 0.0, feedback=True)
    out = run(p, noise(4800, 0.1), 12)  # rumore largo: nessun picco stretto
    assert np.abs(out).max() > 0.1 and p._fb._freqs == [0.0] * 6


@pytest.mark.parametrize("mic,out,same", [
    ("CABLE Output (VB-Audio Virtual Cable)", "CABLE Input (VB-Audio Virtual Cable)", True),
    ("CABLE Output (VB-Audio Virtual Cable) · ch 2", "CABLE In 16ch (VB-Audio Virtual Cable)", True),
    ("Line 1 (Virtual Audio Cable)", "Line 1 (Virtual Audio Cable)", True),
    ("Line 1 (Virtual Audio Cable)", "Line 2 (Virtual Audio Cable)", False),
    ("CABLE-A Output (VB-Audio Cable A)", "CABLE-B Input (VB-Audio Cable B)", False),
    ("CABLE Output (VB-Audio Virtual Cable)", "Altoparlanti (Realtek(R) Audio)", False),
    ("Cuffie (Logitech USB Headset)", "Cuffie (Logitech USB Headset)", False),  # cuffie con microfono: non è un anello
    ("", "", False), ("CABLE Output (VB-Audio Virtual Cable)", None, False)])
def test_same_cable_is_never_both_mic_and_speaker(mic, out, same):
    assert same_cable(mic, out) is same


def test_listener_picks_the_microphone_with_the_voice():
    from karaoke.audio.devices import Listener
    li = Listener({"Uno": (3, 0), "Due": (3, 1), "Tre": (7, 0)})
    assert li.best() is None
    li.hear(3, np.array([[0.01, 0.02], [-0.03, 0.01]], np.float32))
    assert li.best() is None  # solo rumore di fondo
    li.hear(3, np.array([[0.08, -0.5]], np.float32))  # la stessa voce arriva piano anche nel primo
    li.hear(7, np.array([[0.1]], np.float32))
    assert li.best() == "Due"
