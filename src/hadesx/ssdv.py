# HADESx Decoder  -  https://github.com/N6RFM/HADESx-Decoder
# Authors: N6RFM, with Claude (an AI assistant made by Anthropic).
# Licence: MIT (see LICENSE).
# Follows the method of AMSAT-EA's run_ssdv.bat; the packet format is Philip Heron's SSDV (NOTICE.md, section 10).
"""hadesx-ssdv FOLDER - put the SSDV image packets of a per-type output folder together into pictures.

    hadesx-ssdv ~/pass-folder                 # list the images found, packet by packet
    hadesx-ssdv ~/pass-folder --image 218     # build hades_sa_image_218.ssdv (and the JPEG if the `ssdv` program is installed)
    hadesx-ssdv ~/pass-folder --all           # every image
    hadesx-ssdv ~/pass-folder --merge other-station.zip    # add another station's packets, but only where they are the same picture

HADES-SA sends its camera pictures as standard SSDV packets (256 bytes, Reed-Solomon protected, github.com/fsphil/ssdv).
`hadesx-decode --outdir FOLDER` stores every verified packet as sat_NN_type_10_ssdv_img_III_packet_PPPP.bin, exactly like
AMSAT-EA's Windows tool.  This command does what their run_ssdv.bat does: it merges the packets of one image, in packet
order, into hades_sa_image_III.ssdv and then runs `ssdv -d` to make hades_sa_image_III.jpg.  Every packet is checked again
(CRC-32, and Reed-Solomon repair of a damaged one), a packet that cannot be trusted is left out, and the missing packet
numbers are listed.  The JPEG step needs Philip Heron's `ssdv` program (build it from github.com/fsphil/ssdv, or use the
ssdv-x86.exe from AMSAT-EA's utilities); without it you still get the .ssdv file.
"""
import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import time

from .core import ssdv_crc_ok, ssdv_repair

NAME = re.compile(r'^sat_(\d+)_type_10_ssdv_img_(\d+)_packet_(\d+)\.bin$')


FEC_BYTES = 32            # the last 32 bytes of a packet are Reed-Solomon parity; the CRC-32 does not cover them, so a bit error there goes unnoticed


def _verified(data):
    """The 256 bytes of a good packet (a damaged one repaired with its Reed-Solomon code), or None."""
    if len(data) != 256:
        return None
    if ssdv_crc_ok(data):
        return data
    fixed = ssdv_repair(bytes([251]) + data[5:])
    return b'\x55\x66\xbf\x35\xfb' + fixed[0] if fixed else None


def scan(folder):
    """{image id: {packet id: 256 good bytes}} and the number of packets that could not be used."""
    images, bad = {}, []
    for name in sorted(os.listdir(folder)):
        m = NAME.match(name)
        if not m:
            continue
        with open(os.path.join(folder, name), 'rb') as f:
            data = _verified(f.read())
        if data is None:
            bad.append(name)
            continue
        images.setdefault(int(m.group(2)), {})[int(m.group(3))] = data
    return images, bad


MODE_MULT = {0: 1, 1: 2, 2: 2, 3: 4}                 # MCUs per 16 x 16 block for the four SSDV MCU modes
HISTORY = re.compile(r'^(\d{8})-(\d{6})_sat_\d+_type_10_ssdv_img_(\d+)_packet_(\d+)\.tlm$')


def header(data):
    """The fields of a standard 256-byte SSDV packet that tell where in the picture it belongs."""
    return {'image': data[6], 'packet': (data[7] << 8) | data[8], 'w': data[9], 'h': data[10], 'eoi': bool(data[11] & 4),
            'mode': data[11] & 3, 'mcu': (data[13] << 8) | data[14]}


def ranges_text(numbers):
    """[3, 5, 9, 10, 11] -> '3, 5, 9-11'"""
    out, run = [], []
    for n in sorted(numbers):
        if run and n == run[-1] + 1:
            run.append(n)
        else:
            if run:
                out.append(run)
            run = [n]
    if run:
        out.append(run)
    return ', '.join(str(r[0]) if len(r) == 1 else '%d-%d' % (r[0], r[-1]) for r in out)


def _warnings(hd, eoi, count):
    """The ways in which the packets of one image contradict each other, which happens when packets of two different
    pictures sit under one image number.  One sentence for each; [] when nothing is wrong."""
    out = []
    if len(eoi) > 1:
        out.append('the end-of-image flag is on packets %s, but a picture has only one end: packets of two pictures are mixed' % ranges_text(eoi))
    late = [i for i in hd if count is not None and i >= count]
    if late:
        out.append('packets %s come after the last packet of the picture (%d): packets of another picture are mixed in' % (ranges_text(late), count - 1))
    if len({(h['w'], h['h'], h['mode']) for h in hd.values()}) > 1:
        out.append('the packets do not all have the same picture size or mode: packets of two pictures are mixed')
    back, last = [], None
    for i in sorted(hd):
        m = hd[i]['mcu']
        if m == 0xFFFF:                                  # no block starts in this packet
            continue
        if last is not None and m < last:
            back.append(i)
        last = m
    if back:
        out.append('the position in the picture goes backwards at packet%s %s: packets of different pictures are mixed' % (
            '' if len(back) == 1 else 's', ranges_text(back[:12]) + (' ...' if len(back) > 12 else '')))
    return out


def analyse(packets):
    """What is there and what is missing of one image.  packets: {packet id: 256 bytes}.

    The packet numbers tell which packets are missing.  Each packet also says at which MCU (a 16 x 16 block of the
    picture, counted from the top left, row by row) it starts, so a missing run of packets is placed in the picture
    from its neighbours: its start and end are estimates, good to a few percent.  The last packet of the image carries an
    end-of-image flag; until it has been received, the packets after the highest one received are missing too."""
    ids = sorted(packets)
    hd = {i: header(packets[i]) for i in ids}
    first = hd[ids[0]]
    total = max(1, first['w'] * first['h'] * MODE_MULT[first['mode']])
    eoi = [i for i in ids if hd[i]['eoi']]
    count = max(eoi) + 1 if eoi else None             # number of packets of the image, once its last packet is known
    ids = [i for i in ids if count is None or i < count]
    top = (count - 1) if count else ids[-1]
    missing = [i for i in range(top + 1) if i not in packets]
    step = (hd[ids[-1]]['mcu'] - hd[ids[0]]['mcu']) / float(ids[-1] - ids[0]) if len(ids) > 1 and ids[-1] > ids[0] else max(1.0, total / float(top + 1))
    gaps, i = [], 0
    while i < len(missing):
        a = b = missing[i]
        while i + 1 < len(missing) and missing[i + 1] == b + 1:
            i += 1
            b = missing[i]
        i += 1
        before = max([p for p in ids if p < a], default=None)
        after = min([p for p in ids if p > b], default=None)
        if before is None:
            y0 = 0.0
        elif after is not None:
            y0 = hd[before]['mcu'] + (hd[after]['mcu'] - hd[before]['mcu']) / float(after - before)
        else:
            y0 = hd[before]['mcu'] + step
        y1 = hd[after]['mcu'] if after is not None else total
        y0, y1 = min(max(y0, 0), total), min(max(y1, 0), total)
        gaps.append({'first': a, 'last': b, 'y0': y0 / total, 'y1': max(y0, y1) / total})
    tail = None
    if count is None:                                  # the end of the image has not been received
        y0 = min(total, hd[ids[-1]]['mcu'] + step)
        tail = {'after': ids[-1], 'y0': y0 / total, 'y1': 1.0}
        if tail['y0'] >= 0.999:
            tail = None
    lost = sum(g['y1'] - g['y0'] for g in gaps) + (tail['y1'] - tail['y0'] if tail else 0.0)
    return {'present': len(ids), 'count': count, 'top': top, 'missing': missing, 'gaps': gaps, 'tail': tail,
            'complete': not missing and count is not None, 'covered': max(0.0, 1.0 - lost),
            'rows': first['h'] * 16, 'width': first['w'] * 16, 'ids': ids,
            'warnings': _warnings(hd, eoi, count)}


def bar(info, width=100):
    """One character per packet: # have it, . missing (long images: one per group, + when only some are there); ? = not
    received yet (the end of the image is unknown)."""
    n = info['top'] + 1
    have = set(info['ids'])
    if n <= width:
        s = ''.join('#' if i in have else '.' for i in range(n))
    else:
        per = -(-n // width)
        s = ''
        for a in range(0, n, per):
            grp = range(a, min(n, a + per))
            k = sum(1 for i in grp if i in have)
            s += '#' if k == len(grp) else ('.' if k == 0 else '+')
    return s + ('?' if info['count'] is None else '')


def _pct(x):
    return '%d %%' % round(100 * x)


def describe(image_id, info, new=None):
    """Lines that say how complete an image is and where the gaps are."""
    n = info['present']
    if info['count']:
        head = 'image %3d: %d of %d packets (%s), about %s of the picture' % (image_id, n, info['count'], _pct(n / float(info['count'])), _pct(info['covered']))
    else:
        head = 'image %3d: %d packet%s so far (numbers up to %d), end of the image not received yet, about %s of the picture' % (
            image_id, n, '' if n == 1 else 's', info['top'], _pct(info['covered']))
    if info['complete']:
        head = 'image %3d: all %d packets received' % (image_id, info['count'])
        if info['warnings']:
            head += ', but they contradict each other (see WARNING)'
    lines = [head] + ['  WARNING: ' + w for w in info['warnings']]
    if new:
        lines.append('  new in the latest run: %d packet(s): %s' % (len(new), ranges_text(new)))
    lines.append('  packets: ' + bar(info))
    if info['missing']:
        lines.append('  missing: ' + ranges_text(info['missing']))
    rows = info['rows']
    for g in info['gaps'][:8]:
        nums = '%d' % g['first'] if g['first'] == g['last'] else '%d-%d' % (g['first'], g['last'])
        lines.append('    packet %s: about %s to %s down the picture (rows %d-%d of %d)' % (
            nums, _pct(g['y0']), _pct(g['y1']), round(g['y0'] * rows), round(g['y1'] * rows), rows))
    if len(info['gaps']) > 8:
        lines.append('    ... and %d more gap(s)' % (len(info['gaps']) - 8))
    if info['tail']:
        t = info['tail']
        lines.append('    after packet %d: not received (the end of the image has not arrived): from about %s down, rows %d-%d of %d' % (
            t['after'], _pct(t['y0']), round(t['y0'] * rows), rows, rows))
    return lines


def one_line(image_id, info, new=None):
    """The short form for the summary of a run: how much of the image there is, what is new, what is missing."""
    if info['complete']:
        text = 'image %3d: all %d packets received' % (image_id, info['count'])
    elif info['count']:
        text = 'image %3d: %d of %d packets (%s)' % (image_id, info['present'], info['count'], _pct(info['present'] / float(info['count'])))
    else:
        text = 'image %3d: %d packet%s so far, end not received yet (about %s of the picture)' % (
            image_id, info['present'], '' if info['present'] == 1 else 's', _pct(info['covered']))
    if new:
        text += ', %d new this run' % len(new)
    if info['missing']:
        m = ranges_text(info['missing'])
        text += ', missing ' + (m if len(m) <= 60 else m[:57] + '...')
    if info['warnings']:
        text += ' - WARNING: packets of more than one picture are mixed (hadesx-ssdv FOLDER --image %d says why)' % image_id
    return text


def read_log(folder):
    """The rows of ssdv_log.csv (written whenever a new picture packet is added): dicts with added_utc, received_utc,
    image, packet, recording.  [] when there is no log."""
    import csv
    path = os.path.join(folder, 'ssdv_log.csv')
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            try:
                r['image'], r['packet'] = int(r['image']), int(r['packet'])
            except (KeyError, TypeError, ValueError):
                continue
            rows.append(r)
    return rows


def arrivals(folder):
    """Every stored picture packet with the time it first arrived: the log, plus packets that were stored before the log
    existed (their time comes from the oldest timestamped .tlm copy; no 'added' time).  Sorted by time."""
    rows = read_log(folder)
    known = {(r['image'], r['packet']) for r in rows}
    old = {}
    for name in os.listdir(folder):
        m = HISTORY.match(name)
        if m and (int(m.group(3)), int(m.group(4))) not in known:
            t = '%s-%s-%sT%s:%s:%sZ' % (m.group(1)[:4], m.group(1)[4:6], m.group(1)[6:], m.group(2)[:2], m.group(2)[2:4], m.group(2)[4:])
            key = (int(m.group(3)), int(m.group(4)))
            if key not in old or t < old[key]:
                old[key] = t
    for (img, pkt), t in old.items():
        rows.append({'added_utc': '', 'received_utc': t, 'image': img, 'packet': pkt, 'recording': '(before the log)'})
    return sorted(rows, key=lambda r: (r['received_utc'], r['image'], r['packet']))


def new_since(folder, epoch):
    """{image: [packet ids]} of the picture packets that were added to the folder at or after `epoch` (seconds, UTC)."""
    import calendar
    out = {}
    for r in read_log(folder):
        try:
            whole, _, frac = r['added_utc'].rstrip('Z').partition('.')
            t = calendar.timegm(time.strptime(whole, '%Y-%m-%dT%H:%M:%S')) + (float('0.' + frac) if frac else 0.0)
        except ValueError:
            continue
        if t >= epoch - 0.001:
            out.setdefault(r['image'], []).append(r['packet'])
    return out


def summary_lines(folder, new=None):
    """one_line() for every image of the folder; new = new_since() result."""
    images, _ = scan(folder)
    return [one_line(i, analyse(images[i]), (new or {}).get(i)) for i in sorted(images)]


def _find_ssdv(explicit=None):
    for cand in ([explicit] if explicit else []) + ['ssdv', 'ssdv-x86.exe', 'ssdv.exe']:
        path = shutil.which(cand) if cand and not os.path.isabs(cand) else cand
        if path and os.path.exists(path):
            return path
    return None


def build(folder, image_id, packets, outdir=None, program=None, out=sys.stdout):
    outdir = outdir or folder
    ids = sorted(packets)
    missing = [i for i in range(ids[-1] + 1) if i not in packets]
    path = os.path.join(outdir, 'hades_sa_image_%03d.ssdv' % image_id)
    with open(path, 'wb') as fh:
        for i in ids:
            fh.write(packets[i])
    out.write('image %d: %d packet(s), highest number %d, %d missing -> %s\n' % (image_id, len(ids), ids[-1], len(missing), path))
    if missing:
        for line in describe(image_id, analyse(packets))[1:]:
            out.write(line + '\n')
    prog = _find_ssdv(program)
    if not prog:
        out.write('  no `ssdv` program found: install it (github.com/fsphil/ssdv) and run `ssdv -d %s image.jpg`, or rerun with --ssdv PATH\n' % path)
        return path, None
    jpg = os.path.join(outdir, 'hades_sa_image_%03d.jpg' % image_id)
    res = subprocess.run([prog, '-d', path, jpg], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if res.returncode != 0 or not os.path.exists(jpg):
        out.write('  ssdv failed: %s\n' % res.stdout.decode('latin-1', 'replace').strip())
        return path, None
    out.write('  picture: %s\n' % jpg)
    return path, jpg


PACKET_FILE = re.compile(r'^sat_\d+_type_10_ssdv_img_\d+_packet_\d+\.(bin|tlm)$')


def read_source(source):
    """{file name: bytes} of the picture-packet files (.bin and .tlm) of another station's results: `source` is a folder
    (searched through all its sub-folders) or a .zip of one."""
    files = {}
    if os.path.isdir(source):
        for root, dirs, names in os.walk(source):
            dirs.sort()
            for n in sorted(names):
                if PACKET_FILE.match(n) and n not in files:
                    with open(os.path.join(root, n), 'rb') as f:
                        files[n] = f.read()
    else:
        import zipfile
        with zipfile.ZipFile(source) as z:
            for info in z.infolist():
                n = os.path.basename(info.filename)
                if not info.is_dir() and PACKET_FILE.match(n) and n not in files:
                    files[n] = z.read(info)
    return files


HISTORY_FILE = re.compile(r'^(\d{8})-\d{6}_(sat_\d+_type_10_ssdv_img_(\d+)_packet_(\d+))\.tlm$')


def history_crcs(source, since):
    """{(image, packet, CRC-32 as 8 hex digits)} of the packets that the dated history files of `source` (a folder or a .zip) show
    as received on or after `since` (YYYYMMDD).  A history file is the text report of one frame; its `checksum` line is the
    CRC-32 that the live .bin of that packet carries at bytes 220-223 while that frame is the newest copy."""
    found = set()

    def take(name, text):
        m = HISTORY_FILE.match(name)
        if not m or m.group(1) < since:
            return
        c = re.search(r'checksum\s*:\s*([0-9A-Fa-f]{8})', text)
        if c:
            found.add((int(m.group(3)), int(m.group(4)), c.group(1).upper()))

    if os.path.isdir(source):
        for root, dirs, names in os.walk(source):
            for n in names:
                if HISTORY_FILE.match(n):
                    with open(os.path.join(root, n), 'r', errors='replace') as f:
                        take(n, f.read())
    else:
        import zipfile
        with zipfile.ZipFile(source) as z:
            for info in z.infolist():
                n = os.path.basename(info.filename)
                if not info.is_dir() and HISTORY_FILE.match(n):
                    take(n, z.read(info).decode('ascii', 'replace'))
    return found


def packets_of(files):
    """({image: {packet: 256 good bytes}}, [names that could not be used], {(image, packet): file name}) from read_source()."""
    images, bad, names = {}, [], {}
    for name in sorted(files):
        m = NAME.match(name)
        if not m:
            continue
        data = _verified(files[name])
        if data is None:
            bad.append(name)
            continue
        key = (int(m.group(2)), int(m.group(3)))
        images.setdefault(key[0], {})[key[1]] = data
        names[key] = name
    return images, bad, names


def _same_packet(a, b):
    return a[:-FEC_BYTES] == b[:-FEC_BYTES]


def _shapes(packets):
    return {(header(p)['w'], header(p)['h'], header(p)['mode']) for p in packets.values()}


def judge(mine, theirs):
    """May the packets of one image of another station be added to the same image here?

    The satellite reuses image numbers, and a folder keeps one file per image number and packet number, so two stations can
    hold different pictures under one number.  The packets are added only when everything says it is the same picture:
    the packets both have are identical (everything the CRC-32 protects, i.e. all but the last 32 bytes), the picture size
    and mode agree, neither side has packets beyond the other's last packet, and at least one packet is shared (otherwise
    nothing proves it).  Returns (verdict, packet numbers to add, reason): verdict 'add', 'nothing' (they have nothing we
    lack) or 'skip'."""
    new = sorted(p for p in theirs if p not in mine)
    if not new:
        return 'nothing', [], ''
    if not mine:
        return 'add', new, 'a new image'
    shared = sorted(p for p in theirs if p in mine)
    differ = [p for p in shared if not _same_packet(mine[p], theirs[p])]
    if differ:
        return 'skip', new, '%d of the %d packets both stations have differ: a different picture with the same number' % (len(differ), len(shared))
    if not _shapes(theirs) <= _shapes(mine):
        return 'skip', new, 'the picture size or mode is not the same'
    end_mine, end_theirs = analyse(mine)['count'], analyse(theirs)['count']
    if end_mine is not None and max(theirs) >= end_mine:
        return 'skip', new, 'it has packets beyond the end of the picture in this folder: a different picture'
    if end_theirs is not None and max(mine) >= end_theirs:
        return 'skip', new, 'this folder has packets beyond the end of its picture: a different picture'
    if analyse(mine)['warnings']:
        return 'skip', new, 'the packets already here contradict each other (a mixed picture, see hadesx-ssdv --image N), so nothing is added to it'
    both = dict(mine)
    both.update({p: theirs[p] for p in new})
    after = analyse(both)['warnings']
    if after:
        return 'skip', new, 'with them the packets would contradict each other (%s)' % after[0]
    if not shared:
        return 'skip', new, 'no packet in common, so nothing shows that it is the same picture'
    return 'add', new, ''


def merge(folder, source, dry_run=False, program=None, out=None, since=None):
    """Add the picture packets of another station's results (`source`: folder or .zip) to `folder` wherever judge() says it is
    the same picture; nothing already there is changed.  Returns {image: [packet numbers added]}."""
    out = out or sys.stdout
    mine, _ = scan(folder)
    files = read_source(source)
    theirs, bad, names = packets_of(files)
    if since and theirs:
        dated = history_crcs(source, since)
        if not dated:
            out.write('--since %s: %s has no dated history files (YYYYMMDD-HHMMSS_sat_...tlm) from that day on, so nothing can be merged.\n' % (since, source))
            return {}
        dropped = 0
        for image in list(theirs):
            for p in list(theirs[image]):
                if (image, p, theirs[image][p][220:224].hex().upper()) not in dated:
                    del theirs[image][p]
                    dropped += 1
            if not theirs[image]:
                del theirs[image]
        out.write('--since %s: %d packet(s) of %s are older than that (or have no history file) and are left out.\n' % (since, dropped, source))
    if not theirs:
        out.write('no SSDV packets (sat_NN_type_10_ssdv_img_III_packet_PPPP.bin) found in %s\n' % source)
        return {}
    label = os.path.basename(os.path.normpath(source))
    added, skipped, nothing = {}, 0, 0
    for image in sorted(theirs):
        verdict, ids, reason = judge(mine.get(image, {}), theirs[image])
        if verdict == 'nothing':
            nothing += 1
            continue
        if verdict == 'skip':
            skipped += 1
            out.write('image %3d: NOT merged (%d packet(s) would have been new): %s\n' % (image, len(ids), reason))
            continue
        combined = dict(mine.get(image, {}))
        combined.update({p: theirs[image][p] for p in ids})
        info = analyse(combined)
        state = 'now all packets received' if info['complete'] else ('still missing %s' % ranges_text(info['missing']) if info['missing'] else 'the end of the image has not arrived yet')
        out.write('image %3d: %s %d packet(s) (%s)%s: %s\n' % (image, 'would add' if dry_run else 'added', len(ids), ranges_text(ids),
                                                         ', ' + reason if reason else '', state))
        added[image] = ids
        if dry_run:
            continue
        for p in ids:
            base = names[(image, p)][:-4]
            with open(os.path.join(folder, base + '.bin'), 'wb') as f:
                f.write(theirs[image][p])
            if base + '.tlm' in files:
                with open(os.path.join(folder, base + '.tlm'), 'wb') as f:
                    f.write(files[base + '.tlm'])
        _log_merged(folder, image, ids, label)
    total = sum(len(v) for v in added.values())
    out.write('%s %d packet(s) into %d image(s); %d image(s) not merged (see above); %d image(s) had nothing new.%s\n' % (
        'Would add' if dry_run else 'Added', total, len(added), skipped, nothing, '  Nothing was changed (--dry-run).' if dry_run else ''))
    if bad:
        out.write('%d packet file(s) of %s could not be used (wrong length or CRC-32 that cannot be repaired).\n' % (len(bad), label))
    if added and not dry_run:                                   # make the pictures that changed
        images, _ = scan(folder)
        made = False
        for image in sorted(added):
            buf = io.StringIO()
            _, jpg = build(folder, image, images[image], program=program, out=buf)
            made = made or bool(jpg)
            for line in buf.getvalue().splitlines():
                if 'picture:' in line:
                    out.write(line + '\n')
        if not made:
            out.write('The .ssdv files are rebuilt; the JPEGs need the `ssdv` program (see docs/installing.md).\n')
    return added


OTHERS = 'other-stations'
STEM = re.compile(r'^(sat_\d+_type_10_ssdv_img_(\d+)_packet_(\d+))\.(bin|tlm)$')


def received_here(folder):
    """{(image, packet)} that this station received itself: the arrival log (packets added by --merge do not count) and the
    packets stored before the log existed (they have timestamped .tlm copies)."""
    return {(r['image'], r['packet']) for r in arrivals(folder) if not str(r.get('recording', '')).startswith('merged from')}


def set_aside_others(folder, dry_run=False, program=None, out=None):
    """Take packets that this station did not receive itself (copied in from another station by hand) out of every image
    that it did receive packets of itself, so that such a picture is the picture this station heard and nothing else.  The
    packets are moved, not deleted, into FOLDER/other-stations/.  Images made of nothing but outside packets are left alone.
    Returns {image: [packet numbers moved]}."""
    out = out or sys.stdout
    images, _ = scan(folder)
    mine = received_here(folder)
    stems = {}
    for name in sorted(os.listdir(folder)):
        m = STEM.match(name)
        if m:
            stems.setdefault((int(m.group(2)), int(m.group(3))), []).append(name)
    moved, only_outside = {}, 0
    for image in sorted(images):
        own = [p for p in images[image] if (image, p) in mine]
        other = [p for p in images[image] if (image, p) not in mine]
        if own and other:
            moved[image] = other
        elif other:
            only_outside += 1
    side = os.path.join(folder, OTHERS)
    for image, ids in sorted(moved.items()):
        out.write('image %3d: %s %d packet(s) that this station did not receive itself (%s); it received %d itself\n' % (
            image, 'would set aside' if dry_run else 'set aside', len(ids), ranges_text(ids), len(images[image]) - len(ids)))
        if dry_run:
            continue
        os.makedirs(side, exist_ok=True)
        for p in ids:
            for name in stems.get((image, p), []):
                os.replace(os.path.join(folder, name), os.path.join(side, name))
    total = sum(len(v) for v in moved.values())
    if not moved:
        out.write('Nothing to set aside: every image holds only packets this station received itself, or only packets from other stations.\n')
    else:
        out.write('%s %d packet(s) of %d image(s)%s.  %d image(s) hold only packets from other stations and are left as they are.\n' % (
            'Would set aside' if dry_run else 'Set aside', total, len(moved),
            '  Nothing was changed (--dry-run)' if dry_run else ' into %s, nothing was deleted' % side, only_outside))
        if not dry_run:
            out.write('Packets of another station that belong to the same picture can come back safely with: hadesx-ssdv %s --merge SOURCE\n' % folder)
    if moved and not dry_run:
        images, _ = scan(folder)
        for image in sorted(moved):
            buf = io.StringIO()
            build(folder, image, images[image], program=program, out=buf)
            for line in buf.getvalue().splitlines():
                if 'picture:' in line:
                    out.write(line + '\n')
    return moved


def _log_merged(folder, image, ids, label):
    """One line per added packet in ssdv_log.csv, like the packets of a run (the reception time is not known)."""
    import csv
    path = os.path.join(folder, 'ssdv_log.csv')
    fresh = not os.path.exists(path)
    now = time.time()
    stamp = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(now)) + '.%03dZ' % int((now % 1) * 1000)
    with open(path, 'a', newline='') as f:
        w = csv.writer(f)
        if fresh:
            w.writerow(['added_utc', 'received_utc', 'image', 'packet', 'recording'])
        for p in ids:
            w.writerow([stamp, '', image, p, 'merged from ' + label])


def main(argv=None):
    ap = argparse.ArgumentParser(prog='hadesx-ssdv', description=__doc__.split('\n\n')[0])
    ap.add_argument('folder', help='the --outdir folder of hadesx-decode (or the folder of AMSAT-EA\'s Windows tool)')
    ap.add_argument('--image', type=int, action='append', help='image id to build (repeatable)')
    ap.add_argument('--all', action='store_true', help='build every image found')
    ap.add_argument('--outdir', help='where to write the .ssdv and .jpg files (default: the folder itself)')
    ap.add_argument('--ssdv', help='path of the `ssdv` program (default: looked up on the PATH)')
    ap.add_argument('--log', action='store_true', help='list when every picture packet arrived (ssdv_log.csv), newest last')
    ap.add_argument('--merge', metavar='SOURCE', help="add the picture packets of another station's results (a folder, or a .zip of one) to FOLDER, "
                    "but only for images that are the same picture; the others are skipped and listed, nothing is overwritten")
    ap.add_argument('--since', metavar='YYYYMMDD', help='with --merge: take only packets that the dated history files of SOURCE show were received on or after this day (image numbers come back after weeks, so older copies are another picture)')
    ap.add_argument('--set-aside', action='store_true', help='move the packets that this station did not receive itself (copied from another station) out of the images it did receive, into FOLDER/other-stations/ (nothing is deleted); then --merge puts back those that are the same picture')
    ap.add_argument('--dry-run', action='store_true', help='with --merge or --set-aside: only say what would be done, change nothing')
    args = ap.parse_args(argv)
    if not os.path.isdir(args.folder):
        sys.exit('hadesx-ssdv: %s is not a folder' % args.folder)
    if args.dry_run and not (args.merge or args.set_aside):
        ap.error('--dry-run goes with --merge or --set-aside')
    if args.since and not (args.merge and len(args.since) == 8 and args.since.isdigit()):
        ap.error('--since YYYYMMDD (eight digits) goes with --merge')
    if args.set_aside and args.merge:
        ap.error('use --set-aside and --merge one after the other')
    if args.set_aside:
        set_aside_others(args.folder, dry_run=args.dry_run, program=args.ssdv)
        return 0
    if args.merge:
        import zipfile
        if not (os.path.isdir(args.merge) or (os.path.isfile(args.merge) and zipfile.is_zipfile(args.merge))):
            sys.exit('hadesx-ssdv: %s is not a folder or a .zip file' % args.merge)
        merge(args.folder, args.merge, dry_run=args.dry_run, program=args.ssdv, since=args.since)
        return 0
    images, bad = scan(args.folder)
    if not images:
        print('no SSDV packets (sat_NN_type_10_ssdv_img_III_packet_PPPP.bin) in %s' % args.folder)
        return 0
    if bad:
        print('%d packet file(s) skipped (wrong length or CRC-32 that cannot be repaired): %s' % (len(bad), ', '.join(bad[:5]) + (' ...' if len(bad) > 5 else '')))
    if args.log:
        rows = [r for r in arrivals(args.folder) if not args.image or r['image'] in args.image]
        print('%-20s  %-20s  %5s  %6s  %s' % ('received (UTC)', 'added (UTC)', 'image', 'packet', 'recording'))
        for r in rows:
            print('%-20s  %-20s  %5d  %6d  %s' % (r['received_utc'], r['added_utc'] or '-', r['image'], r['packet'], r['recording']))
        print('%d packet(s)' % len(rows))
        return 0
    wanted = sorted(images) if args.all else (args.image or [])
    if not wanted:
        for i in sorted(images):
            for line in describe(i, analyse(images[i]), None):
                print(line)
        print('build one with --image N (or --all); when each packet arrived: --log')
        return 0
    for i in wanted:
        if i not in images:
            print('image %d: no packets in this folder' % i)
            continue
        build(args.folder, i, images[i], args.outdir, args.ssdv)
    return 0


if __name__ == '__main__':
    sys.exit(main())
