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


def pkt(image, number, content=0, eoi=False, w=20, h=15, tail_error=False, mcu=None):
    """A good 256-byte SSDV packet (CRC-32 and Reed-Solomon parity right).  `content` makes a different picture."""
    b = bytearray(256)
    b[0], b[1], b[6] = 0x55, 0x66, image
    b[7], b[8], b[9], b[10], b[11] = number >> 8, number & 255, w, h, 0x18 | (4 if eoi else 0)
    position = number * 60 if mcu is None else mcu
    b[13], b[14] = position >> 8, position & 255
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
    assert 'image   1: added 2 packet(s) (2, 4): now all packets received' in out and 'Added 2 packet(s) into 1 image(s); 0 image(s) not merged' in out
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


def test_packets_that_would_contradict_each_other_are_not_merged(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(8, n): pkt(8, n) for n in (0, 1, 2)})
    theirs = write(tmp_path / 'theirs', {(8, 1): pkt(8, 1), (8, 3): pkt(8, 3, mcu=10)})              # packet 3 would start before packet 2
    assert 'would contradict each other' in run(mine, theirs, capsys)
    assert sorted(ssdv.scan(str(mine))[0][8]) == [0, 1, 2]


def test_an_image_that_already_contradicts_itself_gets_nothing_added(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(9, 0): pkt(9, 0), (9, 1): pkt(9, 1), (9, 2): pkt(9, 2, mcu=5)})   # position goes backwards
    theirs = write(tmp_path / 'theirs', {(9, 1): pkt(9, 1), (9, 4): pkt(9, 4, mcu=400)})
    assert 'already here contradict each other' in run(mine, theirs, capsys)


def log_rows(folder, rows):
    import csv
    with open(str(folder / 'ssdv_log.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['added_utc', 'received_utc', 'image', 'packet', 'recording'])
        for image, packet, recording in rows:
            w.writerow(['2026-12-01T00:00:00.000Z', '2026-12-01T00:00:00Z', image, packet, recording])


def test_set_aside_takes_back_packets_that_this_station_did_not_receive(tmp_path, capsys):
    f = write(tmp_path / 'f', {(3, 0): pkt(3, 0), (3, 1): pkt(3, 1), (3, 2): pkt(3, 2), (4, 0): pkt(4, 0), (4, 1): pkt(4, 1),
                               (5, 0): pkt(5, 0), (5, 1): pkt(5, 1)})
    log_rows(f, [(3, 0, 'a.iq'), (3, 1, 'a.iq'), (5, 0, 'b.iq'), (5, 1, 'merged from bristol.zip')])
    assert ssdv.main([str(f), '--set-aside', '--dry-run']) == 0
    out = capsys.readouterr().out
    assert 'would set aside 1 packet(s)' in out and 'Nothing was changed' in out and 'image   4' not in out
    assert (f / 'sat_03_type_10_ssdv_img_003_packet_0002.bin').exists()
    assert ssdv.main([str(f), '--set-aside', '--ssdv', NO_SSDV]) == 0
    out = capsys.readouterr().out
    assert 'image   3: set aside 1 packet(s)' in out and 'image   5: set aside 1 packet(s)' in out and '1 image(s) hold only packets from other stations' in out
    side = f / 'other-stations'
    assert sorted(os.listdir(str(side))) == ['sat_03_type_10_ssdv_img_003_packet_0002.bin', 'sat_03_type_10_ssdv_img_003_packet_0002.tlm',
                                             'sat_03_type_10_ssdv_img_005_packet_0001.bin', 'sat_03_type_10_ssdv_img_005_packet_0001.tlm']
    images, _ = ssdv.scan(str(f))
    assert sorted(images[3]) == [0, 1] and sorted(images[4]) == [0, 1] and sorted(images[5]) == [0]
    assert ssdv.main([str(f), '--set-aside']) == 0
    assert 'Nothing to set aside' in capsys.readouterr().out
    with pytest.raises(SystemExit):
        ssdv.main([str(f), '--set-aside', '--merge', str(tmp_path)])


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


def history(folder, stamp, image, number, data):
    base = '%s_sat_03_type_10_ssdv_img_%03d_packet_%04d.tlm' % (stamp, image, number)
    (folder / base).write_text('*** SSDV frame received ***\nimage id  : %d\npacket id : %d\nchecksum  : %s\nFEC       : 00\n' % (image, number, data[220:224].hex().upper()))


def test_since_takes_only_the_packets_of_the_newer_run(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(6, n): pkt(6, n, content=2, eoi=(n == 4)) for n in (0, 1, 3, 4)})
    newer, older = pkt(6, 2, content=2), pkt(6, 5, content=1)
    shared = pkt(6, 1, content=2)
    theirs = write(tmp_path / 'theirs', {(6, 1): shared, (6, 2): newer, (6, 5): older})
    history(theirs, '20261213-080859', 6, 2, newer)
    history(theirs, '20261213-080850', 6, 1, shared)
    history(theirs, '20261015-010101', 6, 5, older)
    out = run(mine, theirs, capsys, '--since', '20261206')
    assert '1 packet(s) of' in out and 'left out' in out
    assert 'image   6: added 1 packet(s) (2): now all packets received' in out
    assert sorted(ssdv.scan(str(mine))[0][6]) == [0, 1, 2, 3, 4]


def test_since_needs_history_files_and_a_well_formed_date(tmp_path, capsys):
    mine = write(tmp_path / 'mine', {(6, 0): pkt(6, 0)})
    theirs = write(tmp_path / 'theirs', {(6, 1): pkt(6, 1)})
    assert 'no dated history files' in run(mine, theirs, capsys, '--since', '20261206')
    assert sorted(ssdv.scan(str(mine))[0][6]) == [0]
    with pytest.raises(SystemExit):
        ssdv.main([str(mine), '--merge', str(theirs), '--since', 'December'])
    with pytest.raises(SystemExit):
        ssdv.main([str(mine), '--since', '20261206'])
