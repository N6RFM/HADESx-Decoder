# HADESx Decoder  -  https://github.com/N6RFM/HADESx-Decoder
# Authors: N6RFM, with Claude (an AI assistant made by Anthropic).
# Licence: MIT (see LICENSE).
"""Command line decoder:  hadesx-decode capture.iq --fs 50000"""
import argparse
import datetime
import json
import os
import re
import sys
import time

import numpy as np

from .core import (DllDecoder, FskCentreTracker, MultiBaudDeframer, SOURCES, VOICE_TYPES, format_frame, parse_bauds, type_name)
from .frontend import FrontEnd
from .iqfile import IQFile, IQFormatError, recorder_to_utc


def _read_iq(path, fmt):
    if fmt == 'cf32':
        return np.fromfile(path, dtype=np.complex64)
    if fmt == 'cs16':
        a = np.fromfile(path, dtype=np.int16).astype(np.float32) / 32768.0
        return (a[0::2] + 1j * a[1::2]).astype(np.complex64)
    if fmt == 'cu8':
        a = np.fromfile(path, dtype=np.uint8).astype(np.float32)
        return ((a[0::2] - 127.5) / 127.5 + 1j * (a[1::2] - 127.5) / 127.5).astype(np.complex64)
    raise SystemExit('unknown --format')


def guess_rec_start(path):
    """Recording start time (epoch seconds, UTC) from the file name (see iqfile.start_from_name), or None."""
    from .iqfile import start_from_name
    return start_from_name(path)


def build_parser():
    ap = argparse.ArgumentParser(
        prog='hadesx-decode',
        description='Decode UNNE-1B (HADES-E2) 200 bd FSK telemetry and voice from an IQ recording. '
                    'The FSK centre is tracked automatically (Doppler), no tuning needed.')
    ap.add_argument('iq', help='IQ recording: a WAV file (stereo I/Q: the sample rate is read from it), or a raw file '
                               '(complex float32 by default)')
    ap.add_argument('--fs', default=None,
                    help='IQ sample rate in Hz. Read from a WAV header or a file name like ..._50000SPS_..., else 50000. '
                         '"guess" works it out from the signal (for files whose header has no usable rate)')
    ap.add_argument('--format', default='auto', choices=['auto', 'cf32', 'cs16', 'cu8', 'wav'],
                    help='sample format: auto (default: a .wav file is read as WAV, anything else as cf32 = GNU Radio / SDR '
                         'complex float), cs16 / cu8 = 16-bit / 8-bit interleaved I/Q')
    ap.add_argument('--guess-samples', type=int, default=24000000,
                    help='with --fs guess: how many samples from the start of the file to examine for each candidate rate '
                         '(default 24 million, which is 24 s at 1 Msps: raise it if the signal comes later in the file)')
    ap.add_argument('--swap-iq', action='store_true',
                    help='exchange I and Q (use it if a recording decodes nothing: some recorders write Q first, which mirrors '
                         'the spectrum and turns every bit round)')
    ap.add_argument('--center', default='auto',
                    help='"auto" (default): adaptive tracking of the FSK centre; '
                         'or a fixed offset in Hz')
    ap.add_argument('--baud', default='auto',
                    help='baud rate(s) to try: "auto" (default) = 200 and 800, a number, or a comma separated list '
                         '(UNNE-1B sends 200; HADES-SA alternates 800 and 200; HADES-L 800)')
    ap.add_argument('--min-db', type=float, default=15.0,
                    help='tone detection threshold above the noise floor (default 15 dB)')
    ap.add_argument('--dll', help='path to hadesr.dll: official field-by-field decode via '
                                  'emulation (pip install unicorn pefile)')
    ap.add_argument('--log', help='append decoded frames as JSON lines to this file')
    ap.add_argument('--flips', type=int, default=3,
                    help='max bit errors to try to correct (0-4, default 3)')
    ap.add_argument('--c2out', help='write the raw CODEC2 voice payloads (type 15 / 11) to this file')
    ap.add_argument('--emit-unverified', action='store_true',
                    help='also report length-byte frames whose CRC fails (marked CRC FAIL; for exploring new satellites)')
    ap.add_argument('--voice-wav', help='decode the CODEC2 voice to this WAV (needs c2dec); the satellite name is added to '
                                        'the file name and written inside the file, one WAV per satellite')
    ap.add_argument('--voice-exact-name', action='store_true', help='--voice-wav: do not add the satellite name to the file name')
    ap.add_argument('--outdir', help='folder to update with one file set per frame type, like the Windows '
                                     'SoundModem/KISSGENESIS tool (see docs/output-folder.md)')
    ap.add_argument('--outroot', help='like --outdir, but one sub-folder per satellite inside DIR (unne-1b, hades-sa, hades-l ...): '
                                      'the easy way, see "hadesx --help"')
    ap.add_argument('--rec-start', help='start time of the recording (ISO 8601, UTC) for the time stamps in --outdir; '
                                        'default: read from the file name (..._2026_10_04_T22-48-12...), else now')
    ap.add_argument('--no-history', action='store_true', help='--outdir: do not keep one .tlm file per reception')
    ap.add_argument('--local-time', action='store_true', help='--outdir: label times as local instead of UTC')
    ap.add_argument('--force', action='store_true', help='--outdir: process a recording that was already added')
    ap.add_argument('--voice-speed', type=float, default=1.0,
                    help='time-stretch the voice WAV, pitch preserved (e.g. 1.15)')
    return ap



def type_line(src, typ, n, new=None):
    """One line of the end-of-run summary: how many frames of one type from one satellite, and what kind they are."""
    name = type_name(src, typ)
    if name == '?' and typ in VOICE_TYPES:
        name = 'CODEC2 voice'
    who = SOURCES.get(src)
    line = '   satellite %d (%s) type %2d, %s: %d' % (src, who or 'unknown source', typ, name, n)
    return line if new is None else line + ' (%d new)' % new


def main(argv=None, folders=None, satnogs=None, recorder_time='utc'):
    """folders: {satellite name: folder} overrides for --outroot (from the settings file).
    recorder_time: what the clock of the recorder showed when it named the file or wrote the header: 'utc', 'local' or hours from UTC.
    satnogs: a hadesx.satnogs.Uploader; every valid frame is offered to it (needs a known recording start time)."""
    from scipy import signal
    a = build_parser().parse_args(argv)
    if a.outdir and a.outroot:
        raise SystemExit('use either --outdir (one folder for everything) or --outroot (one folder per satellite), not both')
    out_dir = a.outdir or a.outroot

    bauds = parse_bauds(a.baud)
    fs_arg = a.fs
    if fs_arg == 'guess':
        from .iqfile import guess_sample_rate
        print('working out the sample rate from the signal (tries the standard rates) ...', file=sys.stderr)
        fs_arg, table = guess_sample_rate(a.iq, fmt=a.format, swap=a.swap_iq, max_samples=a.guess_samples,
                                          report=lambda t: print(t, file=sys.stderr))
        if fs_arg is None:
            raise SystemExit('could not work out the sample rate: no standard rate made any frame decode. Try --swap-iq, or give '
                             '--fs HZ if you know it')
        print('sample rate: %d Hz' % fs_arg, file=sys.stderr)
    else:
        try:
            fs_arg = float(fs_arg) if fs_arg is not None else None
        except ValueError:
            raise SystemExit('--fs must be a number of Hz or the word guess')
    try:
        src = IQFile(a.iq, fmt=a.format, fs=fs_arg, swap=a.swap_iq)
    except (IQFormatError, OSError) as e:
        raise SystemExit('cannot read %s: %s' % (a.iq, e))
    fs, total = src.fs, len(src)
    print('%d samples, %.1f s at %.0f sps' % (total, total / fs, fs), file=sys.stderr)
    print('file: %s%s' % (src.describe(), (' (%s)' % src.fs_note) if src.fs_note else ''), file=sys.stderr)

    dll = None
    if a.dll:
        if not os.path.isfile(a.dll):
            print('WARNING: %s not found (looked in %s) - continuing without the official '
                  'decoder. Give the full path to hadesr.dll with --dll.' % (a.dll, os.getcwd()),
                  file=sys.stderr)
        else:
            try:
                dll = DllDecoder(a.dll)
            except ImportError:
                print('WARNING: --dll needs "pip install unicorn pefile" - continuing without '
                      'the official decoder.', file=sys.stderr)
            except ValueError as e:                  # a DLL of another package: say so and carry on without it
                print('WARNING: %s Continuing without it.' % e, file=sys.stderr)

    writer, rec_start, ingest_key, start_known = None, None, None, True

    def received(fr):
        """The time of the frame as a text line (UTC unless --local-time), or nothing when the recording start is unknown."""
        if rec_start is None or not start_known:
            return ''
        d = datetime.datetime.fromtimestamp(int(rec_start + fr['t']), None if a.local_time else datetime.timezone.utc)
        return '\nreceived: %s %s' % (d.strftime('%Y-%m-%d %H:%M:%S'), 'local time' if a.local_time else 'UTC')
    if out_dir:
        from .genesis import FolderWriter
        if a.rec_start:
            rec_start = datetime.datetime.fromisoformat(a.rec_start.replace('Z', '+00:00'))
            if rec_start.tzinfo is None:
                rec_start = rec_start.replace(tzinfo=datetime.timezone.utc)
            rec_start = rec_start.timestamp()
        else:
            rec_start = recorder_to_utc(guess_rec_start(a.iq), recorder_time)
            if rec_start is None and src.start is not None:
                rec_start = recorder_to_utc(src.start, recorder_time)
                print('NOTE: recording start time taken from the WAV header (as the recorder wrote it).', file=sys.stderr)
            elif rec_start is not None:
                print('NOTE: recording start time read from the file name; its time zone is not in the name and is taken as %s '
                      '(--rec-start overrides).' % ('UTC' if recorder_time == 'utc' else 'recorder time = %s' % recorder_time), file=sys.stderr)
        if rec_start is None:
            rec_start = time.time()
            start_known = False
            print('NOTE: no recording start time (--rec-start, or a date in the file name): frames in %s are stamped '
                  'with the current time, like the Windows tool does.' % out_dir, file=sys.stderr)
        else:
            print('recording start (UTC): %s' % datetime.datetime.fromtimestamp(rec_start, datetime.timezone.utc)
                  .strftime('%Y-%m-%d %H:%M:%S'), file=sys.stderr)
        os.makedirs(out_dir, exist_ok=True)
        ingest_key = '%s:%d' % (os.path.basename(a.iq), os.path.getsize(a.iq))
        ingest_path = os.path.join(out_dir, '.hadesx_ingested.json')
        legacy_path = os.path.join(out_dir, '.unne1b_ingested.json')           # before the rename
        done = json.load(open(ingest_path if os.path.exists(ingest_path) else legacy_path)) \
            if os.path.exists(ingest_path) or os.path.exists(legacy_path) else {}
        if ingest_key in done and not a.force:
            print('%s was already added to %s on %s - nothing done (use --force to add it again).'
                  % (os.path.basename(a.iq), out_dir, done[ingest_key]), file=sys.stderr)
            return 0
        if a.outroot:
            from .layout import MultiFolderWriter
            writer = MultiFolderWriter(out_dir, folders, utc=not a.local_time, history=not a.no_history,
                                       fallback=lambda fr: format_frame(fr, dll) + received(fr), source=os.path.basename(a.iq))
        else:
            writer = FolderWriter(out_dir, utc=not a.local_time, history=not a.no_history,
                                  fallback=lambda fr: format_frame(fr, dll) + received(fr), source=os.path.basename(a.iq))

    fe = FrontEnd(fs, bauds=bauds, center=a.center, min_db=a.min_db, max_flips=a.flips, emit_unverified=a.emit_unverified)
    state = {'nf': 0}
    boots = []                                  # UNNE-1B: UTC time of a frame minus its satellite clock = boot time
    voice = {}                                  # {source address: VoiceSet}: voice is kept per satellite
    rec_t0 = recorder_to_utc(guess_rec_start(a.iq) or src.start, recorder_time)

    def handle(frames):
        # approximate time of the frame in the recording (seconds, +-1 s: frames are found
        # once per 1 s block; the tracker delays the stream by its look-ahead)
        t_now = fe.time_now()
        for fr in frames:
            fr['t'] = round(max(t_now, 0.0), 1)
            state['nf'] += 1
            print(format_frame(fr, dll) + received(fr))
            print()
            if (fr.get('src') == 0xC and fr.get('sclock') is not None and fr.get('crc_ok') is True
                    and rec_start is not None and start_known):
                boots.append(rec_start + fr['t'] - fr['sclock'])
            if a.log:
                with open(a.log, 'a') as f:
                    f.write(json.dumps(fr) + '\n')
            if writer is not None:
                writer.write(fr, rec_start + fr['t'])
            if satnogs is not None:
                satnogs.offer(fr, rec_start + fr['t'] if writer is not None and start_known else None)
            if fr.get('voice'):
                from .voice import VoiceSet, c2_frame_from_payload
                vs = voice.setdefault(fr['src'], VoiceSet(fr['src'], os.path.basename(a.iq)))
                vs.add(fr['number'], c2_frame_from_payload(bytes.fromhex(fr['payload'])))
                if rec_t0 is not None and vs.start is None:
                    vs.start = rec_t0 + fr['t']
                if a.c2out:
                    with open(a.c2out, 'ab') as f:
                        f.write(bytes.fromhex(fr['payload']))

    chunk = int(fs)                              # 1 s per block
    pos = 0
    while pos < total:
        x = src.read(pos, chunk)
        pos += len(x)
        handle(fe.push(x))
    handle(fe.flush())
    tracker = fe.tracker
    if fe.auto:
        tags = np.array(tracker.acc_tags) / fs
        cents = np.array(tracker.acc_cent)
        groups = []
        for t, cc in zip(tags, cents):
            if groups and t - groups[-1][-1][0] < 1.0:
                groups[-1].append((t, cc))
            else:
                groups.append([(t, cc)])
        print('FSK signal tracking: %d burst(s) found' % len(groups), file=sys.stderr)
        for g in groups:
            print('  t=%6.1f-%6.1f s  centre %+7.0f Hz  (drift %+.0f Hz)' % (
                g[0][0], g[-1][0], np.median([c_ for _, c_ in g]), g[-1][1] - g[0][1]),
                file=sys.stderr)
    print('%d valid frame(s)' % state['nf'], file=sys.stderr)
    if writer is not None and boots:
        from .layout import clock_check, folder_for
        clock_dir = folder_for(out_dir, 0xC, folders) if a.outroot else out_dir          # next to the UNNE-1B results
        for line in clock_check(clock_dir, os.path.basename(a.iq), boots):
            print(line, file=sys.stderr)
    if writer is not None:
        st = writer.stats
        print('%s updated: %d frame(s) written, %d new data line(s), %d duplicate line(s) skipped, %d file(s) touched'
              % (out_dir, st['frames'], st['new_dat_lines'], st['skipped_duplicates'], len(st['files'])), file=sys.stderr)
        from .genesis import RUN_GAP_DAYS
        for image, dest in st.get('earlier_runs', []):
            print('image %d: its packets were received more than %d days earlier, so it is another picture under a reused number; the old one is kept in %s'
                  % (image, RUN_GAP_DAYS, dest), file=sys.stderr)
        for (src, typ), n in sorted(st['by_type'].items()):
            new = st.get('new_by_type', {}).get((src, typ), 0) if (typ in VOICE_TYPES or (typ == 10 and src != 0xC)) else None     # 0xC = UNNE-1B: its type 10 is the game payload, not a picture
            print(type_line(src, typ, n, new), file=sys.stderr)
        done = json.load(open(ingest_path if os.path.exists(ingest_path) else legacy_path)) \
            if os.path.exists(ingest_path) or os.path.exists(legacy_path) else {}
        done[ingest_key] = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()) + ' UTC'
        json.dump(done, open(ingest_path, 'w'), indent=1)

    if a.voice_wav and voice:
        from .voice import write_voice_wavs
        write_voice_wavs(voice, a.voice_wav, speed=a.voice_speed, exact_name=a.voice_exact_name)
    elif a.voice_wav:
        print('no voice packets found - no WAV written', file=sys.stderr)
    return 0 if state['nf'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
