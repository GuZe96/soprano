import numpy as np

from karaoke.player.cdg import PACKET, PPS, CdgDecoder, HEIGHT, WIDTH


def pkt(inst: int, data: bytes = b"") -> bytes:
    return bytes([9, inst]) + b"\0\0" + data.ljust(16, b"\0") + b"\0" * 4


def colors(inst, *rgb4):
    d = b""
    for r, g, b in rgb4:
        d += bytes([((r << 2) | (g >> 2)) & 0x3F, (((g & 3) << 4) | b) & 0x3F])
    return pkt(inst, d)


def dec(*packets):
    return CdgDecoder(b"".join(packets))


def run(d):
    return d.render_to(d.duration)


def test_palette_decoding():
    d = dec(colors(30, (15, 0, 0), (0, 15, 0), (0, 0, 15)), colors(31, (15, 15, 15)))
    run(d)
    assert d.palette[0].tolist() == [255, 0, 0]
    assert d.palette[1].tolist() == [0, 255, 0]
    assert d.palette[2].tolist() == [0, 0, 255]
    assert d.palette[8].tolist() == [255, 255, 255]


def test_memory_preset_and_non_cdg_packets_ignored():
    d = dec(b"\0" * PACKET, pkt(1, bytes([5])))
    assert (run(d) == 5).all()


def test_tile_normal_pixels():
    rows = bytes([0b100000] + [0] * 11)  # solo il pixel più a sinistra della riga 0
    d = dec(pkt(1, bytes([0])), pkt(6, bytes([2, 7, 1, 3]) + rows))
    pix = run(d)
    y, x = 12, 18
    assert pix[y, x] == 7 and pix[y, x + 1] == 2 and pix[y + 1, x] == 2


def test_tile_xor():
    full = bytes([0x3F] * 12)
    d = dec(pkt(1, bytes([0])), pkt(6, bytes([0, 5, 0, 0]) + full), pkt(38, bytes([0, 3, 0, 0]) + full))
    assert run(d)[0, 0] == 5 ^ 3


def test_tile_out_of_range_ignored():
    d = dec(pkt(6, bytes([1, 1, 31, 63]) + bytes([0x3F] * 12)))
    assert (run(d) == 0).all()


def test_scroll_copy_and_preset():
    full = bytes([0x3F] * 12)
    base = [pkt(1, bytes([0])), pkt(6, bytes([0, 4, 0, 0]) + full)]
    up_copy = run(dec(*base, pkt(24, bytes([0, 0, 0x20]))))  # su di 12, copia
    assert up_copy[HEIGHT - 12, 0] == 4 and up_copy[0, 0] == 0  # la riga uscita rientra in fondo
    up_preset = run(dec(*base, pkt(20, bytes([9, 0, 0x20]))))
    assert up_preset[HEIGHT - 12, 0] == 9 and up_preset[0, 0] == 0
    left = run(dec(*base, pkt(20, bytes([9, 0x20, 0]))))  # sinistra di 6
    assert left[0, 0] == 0 and left[0, WIDTH - 1] == 9


def test_seek_backwards_rewinds():
    full = bytes([0x3F] * 12)
    packets = [pkt(1, bytes([0]))] + [b"\0" * PACKET] * 598 + [pkt(6, bytes([0, 6, 0, 0]) + full)]
    d = dec(*packets)
    assert d.render_to(3.0)[0, 0] == 6
    assert d.render_to(1.0)[0, 0] == 0  # tornando indietro il tile non c'è ancora
    assert d.render_to(3.0)[0, 0] == 6


def test_changed_only_when_there_is_something_new_to_draw():
    d = CdgDecoder(b"".join([bytes([9, 1]) + b"\0" * 22] + [b"\0" * PACKET] * (2 * PPS)))
    d.render_to(1)
    assert d.changed
    d.changed = False
    d.render_to(2)
    assert not d.changed  # solo pacchetti vuoti
    d.render_to(0.5)
    assert d.changed  # tornando indietro si ridisegna


def test_frame_rgb_shape_and_duration():
    d = dec(colors(30, (15, 0, 0)), pkt(1, bytes([0])))
    run(d)
    f = d.frame_rgb()
    assert f.shape == (HEIGHT, WIDTH, 3) and f[0, 0].tolist() == [255, 0, 0]
    assert abs(d.duration - 2 / PPS) < 1e-9


def test_sample_generator_is_valid():
    from make_samples import make_cdg
    d = CdgDecoder(make_cdg(10))
    assert abs(d.duration - 10) < 1e-6
    early = int((d.render_to(0.5) == 1).sum())
    late = int((d.render_to(10) == 1).sum())
    assert early < late and late == WIDTH * HEIGHT
    assert np.unique(d.pix).tolist() == [1]
