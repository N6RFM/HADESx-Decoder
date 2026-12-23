# HADESx Decoder  -  https://github.com/N6RFM/HADESx-Decoder
# Authors: N6RFM, with Claude (an AI assistant made by Anthropic).
# Licence: MIT (see LICENSE).
"""hadesx-ssdv --merge: another station's picture packets are added only where they are the same picture."""
import os
import zipfile
import zlib

import pytest

from hadesx import ssdv
from hadesx.core import rs_ssdv_parity

NO_SSDV = '/nonexistent/ssdv'


def pkt(image, number, content=0, eoi=False, w=20, h=15, tail_error=False):
    """A good 256-byte SSDV packet (CRC-32 and Reed-Solomon parity right).  `content` makes a different picture."""
    b = bytearray(256)
    b[0], b[1], b[6] = 0x55, 0x66, image
    b[7], b[8], b[9], b[10], b[11] = number >> 8, number & 255, w, h, 0x18 | (4 if eoi else 0)
    b[13], b[14] = (number * 60) >> 8, (number * 60) & 255
    for i in range(15, 220):
        b[i] = (content * 31 + number * 7 + i) & 255
    b[220:224] = (zlib.crc32(bytes(b[1:220])) & 0xFFFFFFFF).to_bytes(4, 'big')
    b[224:] = bytes(rs_ssdv_parity(bytes(b[1:224])))
    if tail_error:
        b[250] ^= 0x10                      # a bit error in the part the CRC-32 does not cover
    return bytes(b)


def write(folder, packets):
    os.makedirs(str(folder), exist_ok=True)
    for (image, number), data in packets.items():
        base = 'sat_03_type_10_ssdv_img_%03d_packet_%04d' % (image, number)
        (folder / (base + '.bin')).write_bytes(data)
        (folder / (base + '.tlm')).write_text('packet %d of image %d\n' % (number, image))
    return folder


def run(mine, theirs, capsys, *extra):
    assert ssdv.main([str(mine), '--merge', str(theirs), '--ssdv', NO_SSDV] + list(extra)) == 0
    return capsys.readouterr().out


def test_the_same_picture_gets_the_missing_packets(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(1, n): pkt(1, n, eoi=(n == 4)) for n in (0, 1, 3)})
    theirs = write(tmp_path / 'theirs', {(1, 1): pkt(1, 1, tail_error=True), (1, 2): pkt(1, 2), (1, 4): pkt(1, 4, eoi=True)})
    before = (mine / 'sat_03_type_10_ssdv_img_001_packet_0001.bin').read_bytes()
    out = run(mine, theirs, capsys)
    assert 'image   1: added 2 packet(s) (2, 4): now complete' in out and 'Added 2 packet(s) into 1 image(s); 0 image(s) not merged' in out
    images, bad = ssdv.scan(str(mine))
    assert sorted(images[1]) == [0, 1, 2, 3, 4] and not bad
    assert (mine / 'sat_03_type_10_ssdv_img_001_packet_0001.bin').read_bytes() == before          # nothing already there is changed
    assert (mine / 'sat_03_type_10_ssdv_img_001_packet_0002.tlm').exists()
    assert (mine / 'hades_sa_image_001.ssdv').stat().st_size == 5 * 256
    log = ssdv.read_log(str(mine))
    assert [(r['image'], r['packet']) for r in log] == [(1, 2), (1, 4)] and log[0]['recording'] == 'merged from theirs'


def test_a_different_picture_with_the_same_number_is_not_merged(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(7, n): pkt(7, n, content=1, eoi=(n == 2)) for n in (0, 1, 2)})
    theirs = write(tmp_path / 'theirs', {(7, n): pkt(7, n, content=2) for n in (0, 1, 5)})
    out = run(mine, theirs, capsys)
    assert 'image   7: NOT merged' in out and '2 of the 2 packets both stations have differ' in out
    assert 'Added 0 packet(s) into 0 image(s); 1 image(s) not merged' in out
    assert sorted(ssdv.scan(str(mine))[0][7]) == [0, 1, 2]


def test_no_shared_packet_or_packets_beyond_the_end_are_not_merged(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(3, n): pkt(3, n) for n in (0, 1)})
    theirs = write(tmp_path / 'theirs', {(3, n): pkt(3, n) for n in (5, 6)})
    assert 'no packet in common' in run(mine, theirs, capsys)
    done = write(tmp_path / 'done', {(4, n): pkt(4, n, eoi=(n == 2)) for n in (0, 1, 2)})
    longer = write(tmp_path / 'longer', {(4, 1): pkt(4, 1), (4, 9): pkt(4, 9)})
    assert 'beyond the end of the picture in this folder' in run(done, longer, capsys)
    assert sorted(ssdv.scan(str(done))[0][4]) == [0, 1, 2]


def test_a_different_picture_size_is_not_merged(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(5, 0): pkt(5, 0)})
    theirs = write(tmp_path / 'theirs', {(5, 0): pkt(5, 0, w=10), (5, 1): pkt(5, 1, w=10)})
    out = run(mine, theirs, capsys)
    assert 'image   5: NOT merged' in out


def test_a_new_image_is_added_whole_and_what_is_known_is_left_alone(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(1, 0): pkt(1, 0)})
    theirs = write(tmp_path / 'theirs', {(1, 0): pkt(1, 0), (2, 0): pkt(2, 0), (2, 1): pkt(2, 1)})
    out = run(mine, theirs, capsys)
    assert 'image   2: added 2 packet(s) (0-1), a new image' in out and '1 image(s) had nothing new' in out
    assert sorted(ssdv.scan(str(mine))[0]) == [1, 2]


def test_dry_run_changes_nothing(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(1, 0): pkt(1, 0)})
    theirs = write(tmp_path / 'theirs', {(1, 0): pkt(1, 0), (1, 1): pkt(1, 1)})
    out = run(mine, theirs, capsys, '--dry-run')
    assert 'would add 1 packet(s) (1)' in out and 'Nothing was changed' in out
    assert not (mine / 'sat_03_type_10_ssdv_img_001_packet_0001.bin').exists() and not (mine / 'ssdv_log.csv').exists()


def test_a_zip_with_folders_inside_works_like_a_folder(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(1, 0): pkt(1, 0)})
    src = write(tmp_path / 'src', {(1, 0): pkt(1, 0), (1, 1): pkt(1, 1)})
    with zipfile.ZipFile(str(tmp_path / 'bristol.zip'), 'w') as z:
        for name in os.listdir(str(src)):
            z.write(str(src / name), 'Hadesx_Results/hades-sa/' + name)
    out = run(mine, tmp_path / 'bristol.zip', capsys)
    assert 'image   1: added 1 packet(s) (1)' in out
    assert 'merged from bristol.zip' in [r['recording'] for r in ssdv.read_log(str(mine))]


def test_bad_arguments(tmp_path):
    mine = write(tmp_path / 'mine', {(1, 0): pkt(1, 0)})
    with pytest.raises(SystemExit):
        ssdv.main([str(mine), '--dry-run'])
    with pytest.raises(SystemExit):
        ssdv.main([str(mine), '--merge', str(tmp_path / 'nothing.zip')])
