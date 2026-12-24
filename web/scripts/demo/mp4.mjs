// The smallest MP4 file that holds one H.264 picture track and one AAC sound track.
const numbers =
  (size) =>
  (...list) => {
    const out = Buffer.alloc(size * list.length);
    list.forEach((n, i) => out.writeUIntBE(n, i * size, size));
    return out;
  };
const u8 = numbers(1);
const u16 = numbers(2);
const u32 = numbers(4);
const box = (type, ...parts) => {
  const body = Buffer.concat(parts);
  return Buffer.concat([u32(body.length + 8), Buffer.from(type, "latin1"), body]);
};
const MATRIX = u32(0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000);
const MOVIE_SCALE = 1000;

/** `samples` are {data, key} in order; every sample of a track lasts `ticks` of its `scale`. */
function track({ id, samples, scale, ticks, entry, sound, width = 0, height = 0 }, groups) {
  const media = samples.length * ticks;
  const length = Math.round((media * MOVIE_SCALE) / scale);
  const keys = samples.flatMap((s, i) => (s.key ? [i + 1] : []));
  return box(
    "trak",
    box(
      "tkhd",
      u32(3, 0, 0, id, 0, length, 0, 0),
      u16(0, 0, sound ? 0x100 : 0, 0),
      MATRIX,
      u32(width * 65536, height * 65536),
    ),
    box(
      "mdia",
      box("mdhd", u32(0, 0, 0, scale, media), u16(0x55c4, 0)),
      box("hdlr", u32(0, 0), Buffer.from(sound ? "soun" : "vide"), Buffer.alloc(13)),
      box(
        "minf",
        sound ? box("smhd", u32(0, 0)) : box("vmhd", u32(1, 0, 0)),
        box("dinf", box("dref", u32(0, 1), box("url ", u32(1)))),
        box(
          "stbl",
          box("stsd", u32(0, 1), entry),
          box("stts", u32(0, 1, samples.length, ticks)),
          ...(sound ? [] : [box("stss", u32(0, keys.length, ...keys))]),
          box("stsc", u32(0, groups.length, ...groups.flatMap((g, i) => [i + 1, g.count, 1]))),
          box("stsz", u32(0, 0, samples.length, ...samples.map((s) => s.data.length))),
          box("stco", u32(0, groups.length, ...groups.map((g) => g.offset))),
        ),
      ),
    ),
  );
}

function pictureEntry({ width, height, config }) {
  return box(
    "avc1",
    u32(0),
    u16(0, 1),
    Buffer.alloc(16),
    u16(width, height),
    u32(0x480000, 0x480000, 0),
    u16(1),
    Buffer.alloc(32),
    u16(24, 0xffff),
    box("avcC", config),
  );
}

function soundEntry({ rate, channels, config }) {
  const tag = (type, ...parts) => {
    const body = Buffer.concat(parts);
    return Buffer.concat([u8(type, body.length), body]);
  };
  const decoder = tag(4, u8(0x40, 0x15, 0, 0, 0), u32(0, 0), tag(5, config));
  return box(
    "mp4a",
    u32(0),
    u16(0, 1),
    u32(0, 0),
    u16(channels, 16, 0, 0),
    u32(rate * 65536),
    box("esds", u32(0), tag(3, u16(1), u8(0), decoder, tag(6, u8(2)))),
  );
}

/** Joins the tracks, one second of picture then one second of sound, so it plays while loading. */
export function mp4({ video, audio }) {
  const tracks = [
    { ...video, id: 1, scale: video.fps * 1000, ticks: 1000, entry: pictureEntry(video) },
    { ...audio, id: 2, scale: audio.rate, ticks: 1024, entry: soundEntry(audio), sound: true },
  ];
  const order = [];
  const groups = tracks.map(() => []);
  const taken = tracks.map(() => 0);
  for (let second = 1; tracks.some((t, i) => taken[i] < t.samples.length); second++)
    tracks.forEach((t, i) => {
      const end = Math.min(t.samples.length, Math.ceil((second * t.scale) / t.ticks));
      if (end <= taken[i]) return;
      const data = t.samples.slice(taken[i], end).map((s) => s.data);
      const group = { count: data.length, data: Buffer.concat(data), offset: 0 };
      groups[i].push(group);
      order.push(group);
      taken[i] = end;
    });
  const longest = Math.max(...tracks.map((t) => (t.samples.length * t.ticks) / t.scale));
  const index = () =>
    box(
      "moov",
      box(
        "mvhd",
        u32(0, 0, 0, MOVIE_SCALE, Math.round(longest * MOVIE_SCALE), 0x10000, 0x01000000, 0, 0),
        MATRIX,
        Buffer.alloc(24),
        u32(3),
      ),
      ...tracks.map((t, i) => track(t, groups[i])),
    );
  const start = box("ftyp", Buffer.from("isom"), u32(512), Buffer.from("isomavc1mp41"));
  let offset = start.length + index().length + 8;
  for (const group of order) {
    group.offset = offset;
    offset += group.data.length;
  }
  return Buffer.concat([start, index(), box("mdat", ...order.map((g) => g.data))]);
}
