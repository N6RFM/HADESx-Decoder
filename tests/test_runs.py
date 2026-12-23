# HADESx Decoder  -  https://github.com/N6RFM/HADESx-Decoder
# Authors: N6RFM, with Claude (an AI assistant made by Anthropic).
# Licence: MIT (see LICENSE).
"""A picture that returns under an old image number starts a new picture; the old one is kept in earlier-runs/."""
import os

from hadesx import genesis as g

HERE = os.path.dirname(__file__)
PACKET = os.path.join(HERE, 'data', 'windows_tool', 'sat_03_type_10_ssdv_img_218_packet_0012.bin')
BIN = 'sat_03_type_10_ssdv_img_218_packet_0012.bin'
DAY = 86400
T0 = 1775074700


def frame():
    packet = open(PACKET, 'rb').read()
    return {'type': 10, 'src': 3, 'plain': packet[5:].hex()}


def changed():
    f = frame()
    plain = bytearray(bytes.fromhex(f['plain']))
    plain[100] ^= 0xFF                                            # another payload (the CRC is not looked at by the writer)
    f['plain'] = bytes(plain).hex()
    return f


def test_the_same_picture_in_one_pass_stays_together(tmp_path):
    w = g.FolderWriter(str(tmp_path))
    w.write(frame(), T0)
    w.write(changed(), T0 + 3 * DAY)
    assert not (tmp_path / 'earlier-runs').exists() and 'earlier_runs' not in w.stats


def test_a_returning_number_moves_the_old_picture_aside(tmp_path):
    w = g.FolderWriter(str(tmp_path))
    old = open(PACKET, 'rb').read()
    w.write(frame(), T0)
    (tmp_path / 'hades_sa_image_218.jpg').write_bytes(b'old picture')
    w.write(changed(), T0 + 20 * DAY)
    day = tmp_path / 'earlier-runs' / '20260401'
    assert (day / BIN).read_bytes() == old and (day / 'hades_sa_image_218.jpg').read_bytes() == b'old picture'
    assert (day / BIN.replace('.bin', '.tlm')).exists()
    assert (tmp_path / BIN).read_bytes() != old                    # the new picture starts clean, in the folder
    assert not (tmp_path / 'hades_sa_image_218.jpg').exists()
    assert w.stats['earlier_runs'] == [(218, str(day))]
    assert sum(1 for n in os.listdir(tmp_path) if n.endswith('_sat_03_type_10_ssdv_img_218_packet_0012.tlm')) == 2     # history stays


def test_the_age_comes_from_the_log_after_a_restart(tmp_path):
    g.FolderWriter(str(tmp_path)).write(frame(), T0)
    fresh = g.FolderWriter(str(tmp_path))                          # a later run of the program: it reads what the folder holds
    fresh.write(changed(), T0 + 30 * DAY)
    assert (tmp_path / 'earlier-runs' / '20260401' / BIN).exists()


def test_a_much_older_packet_processed_late_does_not_replace_the_new_picture(tmp_path):
    w = g.FolderWriter(str(tmp_path))
    new = changed()
    w.write(new, T0 + 60 * DAY)
    w.write(frame(), T0)
    assert (tmp_path / BIN).read_bytes() != open(PACKET, 'rb').read()
    assert (tmp_path / 'earlier-runs' / '20260401' / BIN).read_bytes() == open(PACKET, 'rb').read()
    assert len([r for r in open(str(tmp_path / 'ssdv_log.csv')).read().splitlines()[1:]]) == 1            # only the picture in the folder is logged
