# Changelog

## 1.9.0 - 2026-12-23

HADESx Decoder 1.9.0: pictures that are no longer mixed up when the satellite reuses an image number. The folder format is unchanged. Update from 1.8.1 with `git pull`; nothing is lost.

* **A returning image number is another picture.** The satellite's image number is a counter that wraps about every 57 days. When a picture packet arrives for an image whose stored packets are more than 14 days older, the old picture is moved into `earlier-runs/YYYYMMDD/` (nothing is deleted) and the new one starts clean, instead of the newest packets replacing the old ones and mixing two pictures.
* **`hadesx-ssdv FOLDER --merge SOURCE --since YYYYMMDD`:** takes only packets that the dated history files of SOURCE show were received on or after that day (image numbers are reused after weeks, so a station's files can mix two pictures).
* **Pictures are no longer silently degraded.** `hadesx-ssdv` and the end-of-run summary print `WARNING` for an image whose packets contradict each other (two end flags, packets after the end, another picture size, the position in the picture going backwards): the satellite reuses image numbers, so packets of two pictures can end up under one number. "complete" is now said "all N packets received", because the program only knows about packets.
* `--merge` refuses an image that already contradicts itself, or would after the merge.
* **`hadesx-ssdv FOLDER --set-aside [--dry-run]`:** takes packets that this station did not receive itself (copied in by hand from another station) out of the images it did receive, into `other-stations/` (nothing is deleted), and rebuilds the pictures; `--merge` then puts back the safe ones.

## 1.8.1 - 2026-12-23

HADESx Decoder 1.8.1: a safe way to combine two stations' pictures (`hadesx-ssdv --merge`) and an exact count of new voice frames. Update from 1.8.0 with `git pull`; nothing is lost.

* **`hadesx-ssdv FOLDER --merge SOURCE`: a safe way to combine two stations' pictures.** The satellite reuses image numbers, so copying packets between two stations' folders can mix two different pictures. `--merge` (SOURCE is a folder, or a `.zip` of one, with the files at any depth) adds the packets of an image only when the packets both stations have are identical (the last 32 error-correction bytes, which the CRC-32 does not cover, are ignored), the size matches, neither side goes beyond the other's last packet and at least one packet is shared. Other images are skipped and listed with the reason; nothing already in the folder is changed; `--dry-run` only reports. The changed pictures are rebuilt. See docs/output-folder.md.
* **Docs:** the limitations page now says that image numbers are reused and what that means for a folder; the roadmap item "merge several passes" is done; a troubleshooting row for pictures with bands of another picture.
* **Voice frames are counted as new only if never received before.** The folder keeps a list of every voice frame received (`.hadesx_voice`), so a frame heard again, even after another frame with the same number replaced its file, is no longer counted as new. A folder from an earlier version starts from the voice files it already holds.

## 1.8.0 - 2026-11-20

HADESx Decoder 1.8.0 decodes new recordings automatically (`hadesx --watch FOLDER`), counts the new voice frames and picture packets in its summary, and records that AMSAT-EA's newer `unne1b.dll` works. Update from 1.7.2 with `git pull`; nothing is lost.

* **Fix:** UNNE-1B's type 10 (the Nebrija game payload, not a picture) no longer shows a meaningless `(0 new)` in the summary; the count is for voice frames and picture packets only. The summary is explained in [docs/output-folder.md](docs/output-folder.md#the-summary-at-the-end-of-a-run).
* **`hadesx --watch FOLDER` decodes new recordings automatically.** It keeps running and decodes every recording that appears in the folder once it has been unchanged for 60 seconds, each name once (`.hadesx_watch_done`); `--watch-names` and the `watch` / `watch_names` settings choose the folder and the file names. See [docs/settings.md](docs/settings.md#decode-automatically-hadesx---watch).
* **The summary counts new voice frames.** Each voice (and picture) line of the end-of-run summary now ends with `(N new)`: frames that were not in the folder before (voice: or whose audio changed). Decoding the same recording again says `(0 new)`.
* **Docs:** `unne1b.dll` is recorded as working with 1.7.2 (JA3TDW's two runs: types 1, 2, 3, 4, 5, 9, 10 and 14 on real frames).

## 1.7.2 - 2026-11-09

HADESx Decoder 1.7.2 lets the DLL emulator run decoder DLLs that print through fprintf (for example a newer UNNE-1B unne1b.dll). Update from 1.7.1 with `git pull`; nothing is lost.

* **The DLL emulator handles `fprintf`.** A UNNE-1B decoder DLL that prints through `fprintf` (a JA3TDW `unne1b.dll` did) printed `[hadesr.dll import "fprintf" not emulated]` and lost its text. `fprintf`, `fputs`, `fputc`/`putc`, `fwrite` and the stdout/stderr handles are now emulated, and everything printed is captured. Not tested against that DLL itself.

## 1.7.1 - 2026-11-09

HADESx Decoder 1.7.1 reads folders whose file names are in local time (hadesx-report --folder-time) and says more clearly that a frame without field names is still decoded. Update from 1.7.0 with `git pull`; nothing is lost.

* **A clearer hint under frames without a field decoder.** It said `(pass --dll hadesr.dll to get the full field-by-field decode)`, which could be read as the frame not being decoded. It now says the frame is decoded and CRC-checked and that only the field names (voltages, temperatures ...) need AMSAT-EA's DLL.

* **`hadesx-report --folder-time`.** Says what clock the times in the stored file names show: `utc` (default), `local` or hours from UTC (`--folder-time 9`). A folder made by SoundModem + KISSGENESIS names its files in the PC's clock, which `hadesx-report` used to read as UTC; the times it prints are always UTC.

## 1.7.0 - 2026-10-23

HADESx Decoder 1.7.0 shows the time of every frame, shows the whole frame the way other stations do, and warns when a recording's time does not fit the satellite's own clock. Update from 1.6.0 with `git pull`; nothing is lost.

* **The time of every frame is shown.** The console and the `.tlm` text of frames without a field-by-field decoder (UNNE-1B) end with `received: 2026-10-23 02:44:38 UTC` (the recording start plus the frame's place in the recording; `--local-time` labels it local time), so the frame and its time can be copied from the same place.
* **Check of the recording time against the satellite clock.** UNNE-1B frames carry the satellite's seconds since boot, so every recording should give the same boot time. HADESx keeps it in `.hadesx_clock.json` in the output folder and warns when a recording's time does not fit (whole hours: a time-zone mistake; see `recorder_time`). The recording is stored anyway.

* **The whole frame is shown, ready to share.** Frames without a field-by-field decoder (UNNE-1B telemetry without the DLL) now also print `whole frame (type/address byte first, no CRC): AC 50 A8 ...` in the console and in the `.tlm` file. Other stations' tools show the frame this way; the `data (descrambled)` line leaves the first byte out.

## 1.6.0 - 2026-10-22

HADESx Decoder 1.6.0 shows what is missing from your SSDV pictures and names every frame type in the summary. Update from 1.5.0 with `git pull`; nothing is lost.

* **The end-of-run summary says what each frame type is.** Instead of `satellite 3 type 10: 26` it now prints `satellite 3 (HADES-SA) type 10, SSDV image packet: 26` (the satellite and the kind of packet; a source address HADESx does not know is shown as `unknown source`).

* **Picture gaps and arrivals.** `hadesx` now prints, per picture, how many packets there are, how many are new in this run and which are missing. `hadesx-ssdv FOLDER` shows how complete each picture is, a packet map (`#` have it, `.` missing, `?` end not received yet) and where in the picture each gap is (percent and rows, estimated from the neighbouring packets). New in the folder: `ssdv_log.csv` records when each new picture packet arrived (added, received, image, packet, recording), and `hadesx-ssdv FOLDER --log` lists it, including packets stored before the log existed. See [docs/output-folder.md](docs/output-folder.md#which-parts-of-a-picture-are-missing).

* Documentation: the SatNOGS upload was tested against the live site (two HADES-SA frames, shown under "Most Recent Observers" with the right UTC time); the SatNOGS page says how the upload looks there.


## 1.5.0 - 2026-10-13

HADESx Decoder 1.5.0 makes the SatNOGS DB upload ready for everyday use: it sends only frames whose CRC was verified (the PN9 link-test packets are no longer sent), the temporary NORAD IDs of UNNE-1B and HADES-L are documented, and the documentation is brought up to date. Update from 1.4.0 with `git pull`; nothing is lost.

* SatNOGS upload: the PN9 link-test packets (type 13, random data without a CRC) are no longer sent with `include = telemetry`; only frames with a verified CRC are.
* Documentation: the SatNOGS page now lists the temporary NORAD IDs of UNNE-1B (98205) and HADES-L (98206) and what is sent, `.hadesx_satnogs.json` is described in the output-folder and settings pages, the time-zone notes point to `recorder_time`, and README, Windows page and `NOTICE.md` mention the upload.

## 1.4.0 - 2026-10-13

HADESx Decoder 1.4.0 adds an optional **upload of your decoded frames to SatNOGS DB** (db.satnogs.org), and a setting that makes sure the times are UTC whatever clock your recording program uses. Nothing is sent unless you turn it on. Update from 1.3.0 with `git pull`; nothing is lost.

* **Upload to SatNOGS DB (optional).** `hadesx pass.wav --satnogs` sends the CRC-verified frames to db.satnogs.org in the SIDS format (callsign, station position and NORAD IDs come from new `[satnogs]` and `[norad]` sections of the settings file); `--satnogs-dry-run` shows exactly what would be sent and sends nothing. Each frame is sent once (a list is kept in the output folder), only when the recording's start time is known, and voice and picture frames only with `include = all`. See [docs/satnogs.md](docs/satnogs.md).
* **`recorder_time` setting** (and `--recorder-time`): say whether your recording program writes UTC, local time or a fixed offset in its file names; the start is converted to UTC before anything is stored or uploaded.

## 1.3.0 - 2026-10-08

HADESx Decoder 1.3.0 makes everyday use short: one command, `hadesx pass.wav`, decodes a recording and keeps **each satellite in its own folder** with its telemetry, its voice WAV and its pictures, and a small settings file remembers where the results go. An install script makes the commands work from any folder. Update from 1.2.0 with `git pull`; nothing is lost.

* **`hadesx`, the short command.** `hadesx pass.wav` (or several recordings) decodes, stores the results in `<output folder>/unne-1b`, `hades-sa` and `hades-l` (and `maria-g`, `hades-icm` or `other` only if heard), then makes `voice_<SATELLITE>.wav` and the SSDV pictures (`hades_sa_image_NNN.jpg`) in the satellite's own folder. Both are rebuilt from everything stored, so every pass improves them; a recording that was already added is not decoded twice. See [docs/settings.md](docs/settings.md).
* **Settings file** (`hadesx --init`, plain INI, nothing to install): the output folder, the sample rate for raw IQ files, voice on or off and its speed, the paths of the `ssdv` program and `hadesr.dll`, local or UTC times, and a folder name per satellite. `--show-config` shows what is in use. The first file found wins: `--config`, `HADESX_CONFIG`, `hadesx.ini` in the current folder, `~/.config/hadesx/config.ini` (Windows: `%APPDATA%\hadesx\config.ini`). Command line switches win over the file; a mistake in the file stops the run with a clear message.
* **`hadesx-decode --outroot DIR`:** the same one-folder-per-satellite layout for the lower-level command.
* **`tools/install.sh`** (Linux, macOS): `sh tools/install.sh` installs the commands into a private environment and links them into `~/.local/bin`, so `hadesx`, `hadesx-decode`, `hadesx-voice`, `hadesx-report` and `hadesx-ssdv` work from any folder, with nothing to activate and no sudo. `git pull` updates it; `--uninstall` removes it.
* **`hadesx-report`** reads the whole results folder (all satellite sub-folders together) as well as one satellite's folder, and now includes the **voice and image (SSDV) packets by default**; `--no-voice` and `--no-images` leave them out (`--voice` and `--images` are still accepted).
* **Credits:** every code file now starts with a block naming the authors (N6RFM with Claude), the licence and the AMSAT-EA or SSDV work it builds on; `tests/test_docs.py` checks it. `NOTICE.md` has a new section on the SSDV sources (Philip Heron's `ssdv`, AMSAT-EA's utilities).
* **Documentation brought up to date:** README (introduction, quick start, features), new [settings page](docs/settings.md), installing (easy install, the `ssdv` program), Windows (`py -m hadesx.easy`, settings path, `ssdv` on Windows), voice (how the WAV is rebuilt), troubleshooting table for `hadesx`, roadmap and examples. The README, the package description and the pipeline diagram now mention the SSDV pictures.
* About 480 automated tests, including the settings file, the per-satellite folders, `hadesx` end to end on the two-satellite and HADES-SA recordings, and the report on a results folder.

## 1.2.0 - 2026-10-07

HADESx Decoder 1.2.0 decodes the **image packets (SSDV) of HADES-SA** off the air and assembles them into a picture, and fixes a bit-clock problem that made many frames of unscrambled data fail although the signal was strong. It also adds a step-by-step installation guide. Update from 1.1.0 with `git pull`; nothing else changes.

* **Installation guide** `docs/installing.md`: step by step with a virtual environment, a regular install without pip (`PYTHONPATH=src python3 -m hadesx`), and the single-file build; what each error means. README Quick start and Getting started point to it.

* **Bit-clock fix:** the symbol-period tracker is reset to the nominal rate at every burst start and learns the rate from the alternating training pattern, and from the data only gently (within 0.5 %); its noise-floor estimate can no longer climb to the signal during a long continuous burst. Unscrambled data (SSDV image packets, PN9) had pulled the clock off by up to 3 %, so frames were misaligned shortly after the sync word. Your real HADES-SA recording goes from 12 to 43 valid frames (29 SSDV packets of one picture), HADES-L (39) and UNNE-1B (45) unchanged. `examples/iq/hades_sa_ssdv_pass.wav`: a 21 s excerpt with five image packets.
* `--fs guess` prefers, among rates that decode equally well, the one whose tone spacing is a known one (1600 or 1640 Hz).
* **SSDV (HADES-SA images):** the packet layout from AMSAT-EA's specification is implemented: the CRC-32 is checked under every plausible scrambling layout, damaged packets are repaired with the Reed-Solomon code (up to 16 bytes, checked against the FEC of a real packet), and the new `hadesx-ssdv` command assembles the packets of an image into a `.ssdv` file and a JPEG (with the `ssdv` program), as AMSAT-EA's `run_ssdv.bat` does. The packets are sent **without** the scrambler (confirmed off the air); the check still tries every layout, because a CRC-32 pass is proof.
* Documentation: HADES-SA/HADES-L tone spacing confirmed by AMSAT-EA, HADES-ICM no longer in orbit.

## 1.1.0 - 2026-10-06

HADESx Decoder 1.1.0 (the project was called UNNE-1B Decoder) decodes the amateur-radio satellites of AMSAT-EA's HADES family: UNNE-1B (HADES-E2), HADES-SA and HADES-L. The rename, WAV recordings at any sample rate, native HADES-SA and HADES-L decoders checked against AMSAT-EA's own decoders, the per-type folder and its report, and tools to inspect recordings are the main changes. The old command and module names keep working.

* README rewritten for the three satellites: the HADES family opening, a comparison table, a Quick start that decodes the two-satellite SDR Console example, one section per satellite, updated status notes.
* **Renamed to HADESx Decoder** (it covers UNNE-1B / HADES-E2, HADES-SA and HADES-L): package `hadesx`, commands `hadesx-decode`, `hadesx-voice`, `hadesx-report`, `grc/hadesx_decoder.grc`, `dist/hadesx_standalone.py`. The old `unne1b-*` commands, `import unne1b` and `python3 -m unne1b` keep working (deprecated), and folders made before the rename keep their `.unne1b_ingested.json` memory.
* Documentation brought up to date (layout and tests, limitations and roadmap, the signal chain at any sample rate, README introduction) and `tests/test_docs.py`, which keeps every option, tool, module and link documented.
* `unne1b-report FOLDER`: print the telemetry of a per-type output folder on the console, oldest first (`--summary`, `--brief`, `--sat`, `--type`, `--since`, `--until`; `--dll` renders UNNE-1B packets with all their fields from the saved data).
* Example: `examples/iq/sdrconsole_two_satellites.wav`, an excerpt of an SDR Console recording of UNNE-1B and HADES-L shared by José Elías Díaz, EB1AO (WAV, two satellites, two baud rates), with a test.
* `tools/cut_excerpt.py`: cut a small excerpt (segments, filtering to a lower rate, frequency shift for two distant satellites) out of a big recording as a labelled I/Q WAV; `unne1b.iqfile.write_iq_wav`.
* File names of SDR Console, SDR# and HDSDR give the start time and frequency; a WAV with a zero rate field is read from its byte rate; SDR Console's own `auxi` chunk is ignored; `--guess-samples`; `tools/wav_probe.py` and a separate `tools/README.md` documenting the recording survey and probe.
* WAV I/Q recordings (sample rate, format, centre frequency and start time from the header), any sample rate from 48 kHz to several MHz, `--swap-iq`, rate and frequency from a raw file's name, `tools/iq_survey.py`; the single-file build includes all modules again.
* Console output shows the decoded fields of HADES-SA and HADES-L frames; PN9 packets are labelled "no CRC in this packet type" instead of "CRC FAIL - unverified".
* HADES-L: Lofith (type 7) and ICM message (type 15) decoders, HADES-L status and time-series variants, per-Lofith-frame files; HADES-SA and HADES-L decoders verified against each package's own decoder DLL (golden data, `tools/dll_oracle.py`, `tools/compare_with_dll.py`); times are 32-bit and NaN prints as `nan`, like the Windows tool; docs distinguish the three packages.
* Voice WAVs are identified by satellite (file name and tags inside the file) and never mix satellites; `unne1b-voice FOLDER` builds the WAV from a per-type output folder (best pass, `--list-passes`, `--pass`, `--combine`, `--pick`); isolated corrupted frame numbers are dropped; `--voice-wav` output names now end in the satellite name.
* First real HADES-L and HADES-SA recordings: PN9 (and SSDV) packets are taken as received, not descrambled (verified on HADES-L); frames that failed their CRC are never written to the `--outdir` folder; tests with real HADES-L frames.
* Documentation updated after AMSAT-EA's reply (October 2026): attribution and the UNNE-1B document's CC BY 4.0 licence confirmed; the 1125 Hz tone spacing in document v1.01 was an error (about 1.64 kHz is right).
* Per-type output folder (`--outdir`, flowgraph variable `out_dir`): the files of AMSAT-EA's Windows tool, updated in place with unique additions; HADES-SA decoders ported from AMSAT-EA's source and checked on about 7 800 frames against the compiled original; SSDV image packets (CRC-32 checked) and PN9 link tests are recognised.
* HADES-SA / HADES-L frame support: length-byte layout, automatic 200 + 800 baud detection (`--baud`), per-satellite packet type names, `--emit-unverified`; frames of satellites the DLL does not know are shown as raw bytes. Tested with AMSAT-EA's sample frames and synthetic signals only.
* Optional time stamp on the deframer's `hex` port (`hex_time`: none, utc, local, unix, stream; `rec_start` for recordings).
* New `hex` message port on the deframer block: one hex string per decoded frame (the same bytes as the `frames` PDU payload).
* Notes on the origin of `hadesr.dll` (AMSAT-EA's, not Andy UZ7HO's; SoundModem is his) and the tested DLL version (1.08, compiled 5 January 2025).
* Authorship statement added (developed by N6RFM with the help of Claude); copyright holder in LICENSE set to N6RFM.

## 1.0.1 - 2026-10-05

* Voice message identified by ear (the opening of *Don Quijote*); transcript added, docs and honesty notes updated, notice added about the recording's copyright status.
* Attribution expanded: NOTICE.md rewritten to the CC BY 4.0 requirements for AMSAT-EA's documents and code (creator, copyright notices, licence link, source links, list of changes), acknowledgements section in the README, credit comments in the source files.

## 1.0.0 - 2026-10-05

First public version.

* Telemetry decoder for UNNE-1B 200 baud FSK: sync, scrambler (bit-0-skipping x^17+x^12+1), CRC-CCITT over the
  scrambled bytes, soft-decision bit repair.
* Tone-energy demodulator with zero-crossing clock recovery; works on a signal that fades 15 dB during a frame.
* Automatic frequency tracker with 1.2 s look-ahead (no tuning; follows Doppler/oscillator drift).
* CODEC2 voice: 28-bit 700C frames, fixed XOR key, WAV output with optional pitch-preserving speed-up.
* Optional official field decode through `hadesr.dll` emulation.
* GNU Radio Companion flowgraph generated from the same code.
* 64 tests, including a cross-check against AMSAT-EA's reference C scrambler/CRC.
* Example IQ excerpts and results from the pass of 2026-10-04 22:48:12.
