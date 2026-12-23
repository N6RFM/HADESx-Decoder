# Per-type output folder (`--outdir`)

The **HADES-SA and HADES-L** packages of AMSAT-EA's Windows tool (UZ7HO SoundModem + KISSGENESIS + `hadessa.dll` / `hadesl.dll`;
the UNNE-1B package leaves nothing) leave a folder with **one set of files per frame type**. `hadesx-decode --outdir DIR` does the same, so you can look at frames by type, hand a folder to somebody else, and
**add new frames from later passes to the same folder** (voice, images, telemetry) without duplicates.

```bash
hadesx-decode pass1.iq --outdir ~/hades-sa           # first pass: creates the folder
hadesx-decode pass2.iq --outdir ~/hades-sa           # later pass: adds only what is new
```

It is not an export step: the folder *is* the result, updated in place by every run.

To keep the three satellites apart automatically, use `--outroot DIR` (a sub-folder per satellite) or the short command `hadesx`, which
also makes the voice WAV and the pictures and remembers your folder in a settings file: [settings.md](settings.md).

## What is written

For satellite `NN` (the source address: `03` HADES-SA, `12` UNNE-1B) and packet type `TT`:

| File | Content | When |
|---|---|---|
| `sat_NN_type_TT.tlm` | the labelled text of the **latest** packet of that type | replaced each time |
| `sat_NN_type_TT.dat` | **one line per packet**: epoch time, `0`, satellite clock, then the numeric fields | new lines appended |
| `YYYYMMDD-HHMMSS_sat_NN_type_TT.tlm` | the same text, **one file per reception** (history) | new file each time (`--no-history` to skip) |
| `sat_NN_type_14_VV.tlm` / `.dat` | time series: one pair per variable `VV` (0 signal peak ... 5 mean panel temperature) | |
| `sat_NN_type_11_codec2_frame_FFF.bin` | CODEC2 voice frame `FFF`: 40 bytes, ready for `c2dec` | replaced by the newest copy |
| `sat_NN_type_11_codec2_frame_FFF.tlm` | the frame as text (and a timestamped copy per reception) | |
| `sat_NN_type_10_ssdv_img_III_packet_PPPP.bin` | one 256-byte SSDV image packet (image `III`, packet `PPPP`) | replaced by the newest copy |
| `sat_NN_type_10_ssdv_img_III_packet_PPPP.tlm` | the packet header as text | |
| `sat_NN_type_13.dat` | PN9 link test: received bytes in hex, appended; `.tlm` shows the matching rate | |
| `sat_NN_type_15.tlm` | BBS contents (callsign, message, CODEC2 frames); on HADES-L (`sat_05`) the ICM message | |
| `sat_05_type_07_lofith_frame_FFF.tlm` / `.dat` | HADES-L Lofith experiment: one file set per frame number `FFF` (`.dat`: one line per reception) | |
| `.hadesx_ingested.json` | which recordings were already added (see below) | |
| `ssdv_log.csv` | one line for every new picture (SSDV) packet: when it was added, when it was received, image, packet, recording (see below) | |
| `.hadesx_clock.json` | when UNNE-1B booted, worked out from its own clock in each recording; a recording whose time does not fit it gets a warning ([troubleshooting.md](troubleshooting.md)) | |
| `.hadesx_voice` | a short code for every voice frame ever received, so a frame heard again is not counted as new (below) | |
| `.hadesx_satnogs.json` | which frames `hadesx --satnogs` already sent to SatNOGS DB, so none goes twice ([satnogs.md](satnogs.md)) | |

The file names, the text, the `.dat` columns and the `.bin` layouts are those of AMSAT-EA's tool.

### The `.dat` columns

Every line starts with the reception time as epoch seconds (UTC) and a second column that is always `0`
(it is the program's start time, which AMSAT-EA's tool leaves unset).

| Type | Columns after the two time columns |
|---|---|
| 1 power | sclock, spa, spb, spc, spd, spi (mW), vbus1, vbat1, vcpu, vbus2, vbus3, vbat2 (mV), ibat, icpu, ipl (mA), peaksignal, modasignal, lastcmdsignal, lastcmdnoise |
| 2 temperature | tpa, tpb, tpc, tpd, tpe, teps, ttx, ttx2, trx, tcpu (degC) |
| 3 status | sclock, uptime, nrun, npayload, nwire, ntransponder, payload fails, reset cause, battery state, transponder mode, tasks missed, antenna, EEPROM errors, failed task queue, nIOT, strfwd0-3, rx %, telemetry %, transponder %, ptt hp %, ptt lp %, ple %, bwe %, vbat>vbus %, payload frames |
| 4 power ranges | sclock, min then max of vbus1, vbat1, vcpu, vbus2, vbus3, vbat2, ibat, icpu, ipl, then six `ibat_*` values |
| 5 temperature ranges | sclock, 10 minimum then 10 maximum temperatures |
| 8 antenna deploy | v1oc, v1, i1, i1pk, r1, v2oc, v2, r2, t0, td, state begin / end / now, enable, counter, tmp |
| 9 extended power | 10 channels, each: index, name, v, i, p, vpeak, ipeak, ppeak |
| 12 ephemeris | UTC, adr, ful, fdl, TLE epoch, nine TLE values, lat, lon, alt, 0 |
| 14 time series | the 30 samples |

## The summary at the end of a run

```
   satellite 3 (HADES-SA) type 11, CODEC2 voice: 10 (10 new)
   satellite 3 (HADES-SA) type 10, SSDV image packet: 5 (5 new)
   satellite 12 (UNNE-1B) type  2, Temperature: 1
```

One line per satellite and frame type: how many frames of that type the recording gave. On the **voice** and **picture** lines the
number in brackets says how many of them are **new to the output folder**: a voice frame that was never received before (frames are
kept by frame number, so the file holds the newest copy), and a picture packet that was not there before. Decoding the same recording again says `(0 new)`. A voice frame is new only if it was never received before: the folder remembers every voice frame it ever got (`.hadesx_voice`), even after a later frame with the same number replaced its file. Telemetry lines have no such count (their new lines are in
the "new data line(s)" figure above them), and neither does UNNE-1B's type 10, which is a game payload, not a picture.

## Adding passes: what "unique additions" means

* A `.dat` line is **not added if an identical packet is already in the file** (same values; only the time columns are
  ignored). Satellite clocks keep advancing, so a real new transmission always differs.
* A recording that was already added is recognised by name and size (`.hadesx_ingested.json`): running it again does nothing
  unless you give `--force`. This also keeps PN9 statistics and BBS files from being counted twice.
* Voice and image files are keyed by frame number or image/packet number, so a better copy from a later pass replaces the
  older one automatically. The folder fills up pass by pass until every frame or packet is there.
* Different satellites share one folder without clashing (`sat_03_...`, `sat_12_...`).

## Times

AMSAT-EA's tool stamps frames with the computer's clock when they are processed. For a recording that would be meaningless,
so `hadesx-decode` uses the **recording's start time plus the position of the frame**:

* from `--rec-start 2026-10-04T22:48:12Z`, or
* from a date and time in the file name (`unne1b_50000SPS_436888000Hz_2026_10_04_T22-48-12.iq`), or
* else the current time (a note is printed).

All times are **UTC**, and the text says so (`received on UTC time ...`; the original says "local time"). `--local-time`
labels them as local time instead. Accuracy is about one second.

## Using the files

```bash
# voice: concatenate the frames in order and decode (frames missing from the folder are simply absent: see below)
cat $(ls sat_03_type_11_codec2_frame_*.bin | sort) > all.bin
c2dec 700C all.bin voice.raw          # 8 kHz, 16-bit mono

# images: hadesx-ssdv does this for you (see below); by hand, concatenate the packets of one image and decode them
# with the SSDV tool (github.com/fsphil/ssdv), as AMSAT-EA's run_ssdv.bat does
cat sat_03_type_10_ssdv_img_224_packet_*.bin > img224.ssdv
ssdv -d img224.ssdv img224.jpg

# telemetry over time (gnuplot, spreadsheets, ...): columns are in the table above
awk '{print $1, $9}' sat_03_type_01.dat       # epoch, vbus1
```

Voice frames that never arrived leave a gap: `c2dec` would then play the following frames too early. `hadesx-voice FOLDER`
builds the WAV from the folder for you, fills gaps with silence, names the satellite in the file name and inside the file, and
uses the best pass (`--list-passes`, `--pass N`, `--combine`; see [voice.md](voice.md)).

## How faithful it is

`genesis.py` is a Python port of the decoding and file-writing logic of AMSAT-EA's open HADES-SA decoder (credits in
[NOTICE.md](../NOTICE.md)). It was checked against that program compiled from source:

* about 7 800 random frames (600 of each of 13 packet types), compared **byte for byte** for the `.tlm`, `.dat` and `.bin`
  files (clock strings excluded);
* AMSAT-EA's sample frames for every type;
* a fixed set of 69 of those frames is stored in `tests/data/genesis_golden.json` and checked on every test run;
* real files written by the Windows tool (`tests/data/windows_tool/`): a voice frame and an SSDV packet are reproduced
  exactly, and the line structure of the status, power, temperature, time-series, ephemeris, PN9 and BBS text matches.

## Pictures from the SSDV packets: `hadesx-ssdv`

```bash
hadesx-ssdv ~/pass-folder                 # every image: how complete it is, which packets are missing and where in the picture
hadesx-ssdv ~/pass-folder --image 218     # hades_sa_image_218.ssdv, and hades_sa_image_218.jpg if `ssdv` is installed
hadesx-ssdv ~/pass-folder --all
hadesx-ssdv ~/pass-folder --log           # when every picture packet arrived (add --image N for one picture)
hadesx-ssdv ~/pass-folder --merge bristol.zip   # add another station's packets (see below)
```

It does what AMSAT-EA's `run_ssdv.bat` does: the packets of one image are put in packet order into one `.ssdv` file and Philip Heron's
`ssdv -d` (github.com/fsphil/ssdv, or `ssdv-x86.exe` from AMSAT-EA's SSDV utilities) makes the JPEG. Every packet is checked again, a damaged one is
repaired with its Reed-Solomon code or left out, and missing packet numbers are listed. It also works on the folder of the Windows tool.
Build `ssdv` with `git clone https://github.com/fsphil/ssdv && cd ssdv && make`; without it you still get the `.ssdv` file.

### Which parts of a picture are missing

The list (no `--image`) gives, for every image:

```
image  32: 36 of 50 packets (72 %), about 70 % of the picture
  packets: ####..#####..####...#####....#####........###
  missing: 4-5, 11-12, 17-19
    packet 4-5: about 8 % to 14 % down the picture (rows 19-34 of 240)
    packet 11-12: about 27 % to 33 % down the picture (rows 65-79 of 240)
```

* **Which packets:** the packet numbers that never arrived. The line of `#` and `.` has one character per packet (`#` have it, `.` missing; a
  very long image is shown in groups, `+` meaning some of the group). A `?` at the end means the **last packet of the image has not been
  received yet**, so more packets may still be missing after the highest one you have.
* **Where in the picture:** every packet says at which block of the picture (16 x 16 pixels, counted from the top left, row by row) it
  starts. From the neighbours of a gap the program works out roughly how far down the picture the missing part is: the "about 8 % to 14 % down"
  and the rows are **estimates**, good to a few percent. `ssdv` shows a missing part as grey (or a smear) from there to the next packet.
* **How complete:** the first percentage counts packets (only once the last packet of the image has arrived, because only then is the
  total known); "of the picture" estimates how much of the picture area is covered.
* **"All N packets received"** means that every packet number from 0 to the last is there and the last one carries the end flag. It is a
  statement about packets, not about the picture: a blank white or black frame is only 6-8 packets, and it does not prove that the packets
  belong to one picture (see the next point).
* **WARNING:** the satellite reuses image numbers, so the packets stored under one number can come from two different pictures. `hadesx-ssdv`
  (and the end-of-run summary) print `WARNING` for an image whose packets contradict each other: the end flag on two packets, packets after the
  last one, packets of another picture size, or the position in the picture going backwards. Such a picture shows bands or a block of the wrong
  colour. No warning does not prove that a picture is right; look at it.

### Combining the results of two stations: `--merge`

```bash
hadesx-ssdv ~/Desktop/Hadesx_Results/hades-sa --merge bristol.zip --dry-run    # say what would be merged, change nothing
hadesx-ssdv ~/Desktop/Hadesx_Results/hades-sa --merge bristol.zip              # do it, then rebuild the pictures that changed
```

Two stations hear different packets of the same pictures, so putting their packets together fills gaps. `SOURCE` is the other station's results:
its `hades-sa` folder, any folder above it, or a `.zip` of it (no need to unzip first or to dig out the right sub-folder).

**Do not just copy the files.** The satellite reuses image numbers, and a folder keeps one file per image number and packet number, so two
stations can hold *different* pictures under the same number. Copying by number then puts rows of one picture into the other, and the result
looks like a finished picture that is wrong. `--merge` therefore adds the packets of an image only when everything says it is the same picture:

* the packets **both** stations have are identical, apart from the last 32 bytes of the packet, the Reed-Solomon error-correction block that the
  packet's CRC-32 does not cover (a bit error there goes unnoticed and does not touch the picture);
* the picture size and mode agree;
* neither station has packets beyond the other's last packet (the last packet of a picture carries an end flag);
* and at least **one** packet is shared, because otherwise nothing shows that the two are the same picture.

An image that fails any of these is skipped and listed with the reason, for example:

```
image 237: added 2 packet(s) (9, 13): now all packets received
image 113: NOT merged (34 packet(s) would have been new): 1 of the 5 packets both stations have differ: a different picture with the same number
image  96: NOT merged (3 packet(s) would have been new): no packet in common, so nothing shows that it is the same picture
Added 2 packet(s) into 1 image(s); 2 image(s) not merged (see above); 40 image(s) had nothing new.
```

An image that only the other station has is added as it is. Nothing already in the folder is ever changed or removed: only missing packets are
added (`.bin` and `.tlm`), each with a line in `ssdv_log.csv` that says `merged from NAME` (the reception time is not known), and the `.ssdv`
and JPEG of every changed image are rebuilt. A skipped image is not a bad one: run `hadesx-ssdv` on the other station's folder to see it as its own picture.

`--merge` never makes a picture worse: it refuses an image whose packets already contradict each other (a mixed picture) or would after the
merge. The check compares the other station with what the folder holds now, so a mix with no contradiction in it cannot be seen.

### Image numbers come back: `--since`

The satellite reuses image numbers, weeks apart (image 48 was received on 15-17 October and again on 10-13 December, and they are
different pictures). A station's folder keeps the newest copy of each packet number, so its files can be part October and part
December. If the other station keeps dated history files (`YYYYMMDD-HHMMSS_sat_..._packet_NNNN.tlm`), take only the packets of the run you
need; a packet is taken only if its CRC-32 is the `checksum` of a history file dated on or after that day:

```bash
hadesx-ssdv ~/Desktop/Hadesx_Results/hades-sa --merge ~/bristol/Hadesx_Results/hades-sa --since 20261206 --dry-run
```

The usual checks still apply to what is left. Without history files `--since` merges nothing.

### Numbers that come back: `earlier-runs/`

The image number is a counter that wraps about every 57 days, so number 48 in December is another picture than number 48 in October. When a
picture packet arrives for an image whose stored packets were received more than 14 days earlier, the old picture (its packet files and
the `.ssdv` and `.jpg` built from them) is moved, never deleted, into `earlier-runs/YYYYMMDD/` (the day of its first packet), and the new
picture starts clean. The run summary says so. The history copies (`YYYYMMDD-HHMMSS_...tlm`) and `ssdv_log.csv` stay where they are. A packet
received more than 14 days before the ones in the folder (a recording processed late) goes to `earlier-runs/` as well. Packets whose age is
unknown (stored with `history = no` and without a log) never start a new run.

### Taking back a mixed picture: `--set-aside`

If packets of another station were copied into the folder by hand (or by an older version), a picture this station received can be spoiled by
packets of a different picture. The folder knows which packets this station received itself (the arrival log, and the timestamped copies of
older packets); the others did not come from this station's own recordings.

```bash
hadesx-ssdv ~/Desktop/Hadesx_Results/hades-sa --set-aside --dry-run    # say what would be taken back
hadesx-ssdv ~/Desktop/Hadesx_Results/hades-sa --set-aside              # do it
hadesx-ssdv ~/Desktop/Hadesx_Results/hades-sa --merge bristol.zip      # put back, safely, what belongs to the same picture
```

In every image that this station received packets of itself, the packets it did not receive are moved (never deleted) into `other-stations/`
inside the folder, and the pictures are rebuilt. Images made only of packets from other stations are left alone. Packets that were counted as
this station's own because their record is missing (a folder made with `history = no`) would be set aside too, so look at `--dry-run` first;
moving the files back out of `other-stations/` undoes it.

### When new packets arrived

Every time a picture packet is stored that was **not in the folder before**, one line is added to `ssdv_log.csv` in that satellite's folder:
when it was added (UTC), when it was received (UTC), the image, the packet number, and the recording it came from. A packet that is received again
(another pass, or the same recording added again with `--force`) is not new and adds nothing, so the log lists each unique packet exactly once.
`hadesx-ssdv FOLDER --log` prints it sorted by reception time. Packets stored **before** the log existed are listed too, with the time taken from
their oldest timestamped `.tlm` file and "(before the log)" as the recording.

`hadesx` shows the result after every run, one line per image, for example
`image  32: 36 of 50 packets (72 %), 4 new this run, missing 4-5, 11-12, 17-19`: new packets, and what is still missing.

## Printing everything on the console: `hadesx-report`

The folder holds the text of every packet, one file per reception. `hadesx-report` prints them all in one go, oldest first, across
satellites:

```bash
hadesx-report ~/hades-l-sdrc                       # every packet with its labelled fields
hadesx-report ~/hades-l-sdrc --summary             # how many packets of each satellite and type, and when
hadesx-report ~/hades-l-sdrc --brief               # one line per packet (time, satellite, type, satellite clock)
hadesx-report ~/hades-l-sdrc --sat HADES-L --type 1,2 --since 2026-10-05T01:00
hadesx-report ~/hades-l-sdrc | less                # page through it; > report.txt saves it
hadesx-report ~/hadesx-output --summary            # a results folder of `hadesx`: all its satellite sub-folders together
```

| Option | |
|---|---|
| `--summary` / `--brief` | counts per satellite and type / one line per packet |
| `--sat NAMES` | only these satellites: `UNNE-1B`, `HADES-SA`, `HADES-L` or a source address, comma separated |
| `--type N,N` | only these packet types |
| `--since T`, `--until T` | UTC, e.g. `2026-10-05T01:00` |
| `--folder-time ZONE` | the clock of the time in the stored file names: `utc` (the default, what `hadesx` writes), `local` (this computer's) or hours from UTC such as `9` or `-5`. Use it for a folder whose names show your local time, for example one made by SoundModem + KISSGENESIS: without it those times are read as UTC and shown wrong. All times printed are UTC |
| `--dll hadesr.dll` | UNNE-1B packets with all their fields (below) |
| `--no-voice`, `--no-images` | leave out the CODEC2 voice packets / the SSDV image packets (both are included by default; `hadesx-voice` makes the audio, `hadesx-ssdv` the pictures). `--voice` and `--images` are still accepted and do nothing new |

**UNNE-1B fields.** HADES-SA and HADES-L packets are decoded by this project and their text is printed as it is. UNNE-1B packets are
stored as bytes (there is no native UNNE-1B field decoder yet), so without a DLL you see the type, the satellite clock and the raw data.
With `--dll` the report renders them from the saved data using AMSAT-EA's own decoder, which is the one in the **UNNE-1B package**
(`hadesr.dll`; not in this repository; `pip install unicorn pefile`). The recordings need not be decoded again, and the packet's own
reception time replaces the clock the DLL prints.

```bash
unzip UNNE-1B_MARIA-G_GENESIS-M_UZ7HO_Soundmodem_demodulator_and_decoder.zip -d ~/unne-package
hadesx-report ~/hades-l-sdrc --dll ~/unne-package/hadesr.dll --sat UNNE-1B
```

**Many recordings into one folder, then one report:**

```bash
for f in ~/recordings/*.wav; do hadesx-decode "$f" --outdir ~/pass-folder 2>&1 | grep -E "valid frame"; done
hadesx-report ~/pass-folder --summary
hadesx-report ~/pass-folder --dll ~/unne-package/hadesr.dll > ~/pass-folder-report.txt
```

## Differences from the Windows tool

* **Unique additions** (above) and the **recording-start time** are new; the tool has neither.
* Times are labelled UTC.
* Frames whose CRC failed (shown only with `--emit-unverified`) are never written to the folder.
* **UNNE-1B** (`sat_12_...`): the UNNE-1B package writes no files at all, so this is an extension. The file names follow the
  same pattern, but the packet layouts differ from HADES-SA's, so for telemetry the `.tlm` holds our usual text (the
  field-by-field text from `hadesr.dll` if you pass `--dll`) and the `.dat` holds the descrambled frame in hex. UNNE-1B voice
  frames are written exactly like HADES-SA's.
* **HADES-SA and HADES-L** (`sat_03_...`, `sat_05_...`) are decoded natively and match each package's own decoder
  (`hadessa.dll`, `hadesl.dll`) file for file; see the end of [satellites.md](satellites.md).
* The `.bin` of a voice frame is the newest copy received. Voice has no CRC, so a corrupted copy can overwrite a good one;
  a "keep the most frequent copy" option is planned (in one real HADES-SA folder the same voice frame had been received up to
  23 times, in several different versions).
* A divide-by-zero that would crash the original (a corrupt power packet) prints `0` instead.
