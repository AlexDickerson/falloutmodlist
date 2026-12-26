"use strict";
// Reads the drawings in the game's own interface files (.swf), so that the page can show the Vault Boy and the map's
// icons from the player's installed game. Only what those files use is read: shapes with plain colors, sprites, and
// where each frame puts them. Text, pictures and scripts are left out.
//   var art = readSwf(bytes);
//   art.frames(name)            how many frames the main timeline has, or the sprite with that class name
//   art.draw(name, n, inside)   frame n as SVG elements. inside = { instance name: SVG } adds a drawing to a named sprite
//   art.box(name)               [left, top, width, height] around all frames, for the viewBox
window.readSwf = (function () {
  var LENGTHS = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
  var LENGTH_BITS = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
  var BACK = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577];
  var ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];

  // The counts and symbols of a Huffman code, from the length of each symbol's code.
  function code(lengths) {
    var count = [], start = [0], symbols = [], i;
    for (i = 0; i < 16; i++) count[i] = 0;
    lengths.forEach(function (l) { count[l]++; });
    count[0] = 0;
    for (i = 1; i < 16; i++) start[i] = start[i - 1] + count[i - 1];
    lengths.forEach(function (l, s) { if (l) symbols[start[l]++] = s; });
    return { count: count, symbols: symbols };
  }

  // Unpacks deflate data (RFC 1951).
  function inflate(from, at, size) {
    var out = new Uint8Array(size), to = 0, hold = 0, held = 0;
    function bits(n) {
      while (held < n) {
        if (at >= from.length) throw new Error("the file ends early");
        hold |= from[at++] << held;
        held += 8;
      }
      var got = hold & (1 << n) - 1;
      hold >>>= n;
      held -= n;
      return got;
    }
    function symbol(c) {
      for (var n = 1, value = 0, first = 0, index = 0; n < 16; n++) {
        value |= bits(1);
        if (value - first < c.count[n]) return c.symbols[index + value - first];
        index += c.count[n];
        first = first + c.count[n] << 1;
        value <<= 1;
      }
      throw new Error("bad code");
    }
    function fill(n, value) { var a = []; while (n--) a.push(value); return a; }
    for (var last = 0; !last;) {
      last = bits(1);
      var kind = bits(2), letters, distances;
      if (kind === 3) throw new Error("bad block");
      if (kind === 0) {
        hold = held = 0;
        var length = from[at] | from[at + 1] << 8;
        at += 4;
        while (length-- && to < size) out[to++] = from[at++];
        continue;
      }
      if (kind === 1) {
        letters = code(fill(144, 8).concat(fill(112, 9), fill(24, 7), fill(8, 8)));
        distances = code(fill(30, 5));
      } else {
        var nl = bits(5) + 257, nd = bits(5) + 1, nc = bits(4) + 4, lengths = fill(19, 0);
        for (var i = 0; i < nc; i++) lengths[ORDER[i]] = bits(3);
        var short = code(lengths);
        for (lengths = []; lengths.length < nl + nd;) {
          var s = symbol(short);
          if (s < 16) lengths.push(s);
          else lengths = lengths.concat(s === 16 ? fill(3 + bits(2), lengths[lengths.length - 1]) : fill(s === 17 ? 3 + bits(3) : 11 + bits(7), 0));
        }
        letters = code(lengths.slice(0, nl));
        distances = code(lengths.slice(nl, nl + nd));
      }
      for (var got; (got = symbol(letters)) !== 256;) {
        if (got < 256) { out[to++] = got; continue; }
        var many = LENGTHS[got - 257] + bits(LENGTH_BITS[got - 257]), d = symbol(distances), back = to - BACK[d] - bits(d < 4 ? 0 : (d >> 1) - 1);
        while (many--) out[to++] = out[back++];
      }
    }
    return out;
  }

  function Reader(data, at) { this.data = data; this.at = at; this.bit = 0; }
  Reader.prototype = {
    u8: function () { this.align(); return this.data[this.at++]; },
    u16: function () { return this.u8() | this.u8() << 8; },
    u32: function () { return (this.u16() | this.u16() << 16) >>> 0; },
    text: function () { for (var t = "", c; (c = this.u8());) t += String.fromCharCode(c); return t; },
    align: function () { if (this.bit) { this.bit = 0; this.at++; } },
    bits: function (n) {
      for (var v = 0; n--;) {
        v = v * 2 + (this.data[this.at] >> 7 - this.bit & 1);
        if (++this.bit === 8) { this.bit = 0; this.at++; }
      }
      return v;
    },
    signed: function (n) { var v = this.bits(n); return n && v >= Math.pow(2, n - 1) ? v - Math.pow(2, n) : v; },
    rect: function () { this.align(); var n = this.bits(5), r = [this.signed(n), this.signed(n), this.signed(n), this.signed(n)]; this.align(); return r; },
    matrix: function () {
      this.align();
      var m = [1, 0, 0, 1, 0, 0], n;
      if (this.bits(1)) { n = this.bits(5); m[0] = this.signed(n) / 65536; m[3] = this.signed(n) / 65536; }
      if (this.bits(1)) { n = this.bits(5); m[1] = this.signed(n) / 65536; m[2] = this.signed(n) / 65536; }
      n = this.bits(5);
      m[4] = this.signed(n) / 20;
      m[5] = this.signed(n) / 20;
      this.align();
      return m;
    },
    color: function (alpha) { var c = [this.u8(), this.u8(), this.u8()]; c.push(alpha ? this.u8() / 255 : 1); return c; }
  };

  function gradient(r, version) {
    var n = r.u8() & 15, color = null;
    while (n--) { r.u8(); var c = r.color(version > 2); color = color || c; }
    return color;
  }
  function fills(r, version) {
    var n = r.u8(), all = [];
    if (n === 255) n = r.u16();
    while (n--) {
      var type = r.u8();
      if (type === 0) all.push(r.color(version > 2));
      else if (type < 0x20) { r.matrix(); all.push(gradient(r, version)); if (type === 0x13) r.u16(); }
      else { r.u16(); r.matrix(); all.push(null); }  // a picture
    }
    return all;
  }
  function lines(r, version) {
    var n = r.u8(), all = [];
    if (n === 255) n = r.u16();
    while (n--) {
      var width = r.u16() / 20;
      if (version < 4) { all.push({ width: width, color: r.color(version > 2) }); continue; }
      var flags = r.u8();
      r.u8();
      if ((flags >> 4 & 3) === 2) r.u16();
      if (flags & 8) { all.push({ width: width, color: fills({ __proto__: r, u8: r.u8 }, version)[0] }); continue; }
      all.push({ width: width, color: r.color(true) });
    }
    return all;
  }

  // A shape is a run of edges, each with a color on its left and right. For SVG they are put together again by color.
  function shape(r, version) {
    var box = r.rect(), out = [];
    if (version === 4) { r.rect(); r.u8(); }
    var fill = fills(r, version), line = lines(r, version), nf = r.bits(4), nl = r.bits(4), x = 0, y = 0, left = 0, right = 0, pen = 0, areas = {}, strokes = {};
    function close() {
      Object.keys(areas).forEach(function (k) { if (fill[k - 1]) out.push({ d: outline(areas[k]), color: fill[k - 1] }); });
      Object.keys(strokes).forEach(function (k) {
        var l = line[k - 1];
        if (l && l.color) out.push({ d: strokes[k].map(function (e) { return "M" + e[0] + " " + e[1] + edge(e); }).join(""), color: l.color, width: Math.max(l.width, 0.5) });
      });
      areas = {};
      strokes = {};
    }
    function add(cx, cy, tx, ty) {
      var e = [x / 20, y / 20, cx / 20, cy / 20, tx / 20, ty / 20];
      if (right) (areas[right] = areas[right] || []).push(e);
      if (left) (areas[left] = areas[left] || []).push([e[4], e[5], e[2], e[3], e[0], e[1]]);
      if (pen) (strokes[pen] = strokes[pen] || []).push(e);
      x = tx;
      y = ty;
    }
    for (;;) {
      if (r.bits(1)) {
        var straight = r.bits(1), n = r.bits(4) + 2;
        if (straight) {
          var both = r.bits(1), up = !both && r.bits(1), dx = both || !up ? r.signed(n) : 0, dy = both || up ? r.signed(n) : 0;
          add(NaN, NaN, x + dx, y + dy);
        } else {
          var cx = x + r.signed(n), cy = y + r.signed(n);
          add(cx, cy, cx + r.signed(n), cy + r.signed(n));
        }
        continue;
      }
      var flags = r.bits(5);
      if (!flags) break;
      if (flags & 1) { var m = r.bits(5); x = r.signed(m); y = r.signed(m); }
      if (flags & 2) left = r.bits(nf);
      if (flags & 4) right = r.bits(nf);
      if (flags & 8) pen = r.bits(nl);
      if (flags & 16) { close(); r.align(); fill = fills(r, version); line = lines(r, version); nf = r.bits(4); nl = r.bits(4); }
    }
    close();
    return { box: [box[0] / 20, box[2] / 20, box[1] / 20, box[3] / 20], parts: out };
  }
  function edge(e) { return e[2] === e[2] ? "Q" + e[2] + " " + e[3] + " " + e[4] + " " + e[5] : "L" + e[4] + " " + e[5]; }
  function outline(edges) {
    var from = {}, d = "", key = function (x, y) { return x + " " + y; };
    edges.forEach(function (e) { var k = key(e[0], e[1]); (from[k] = from[k] || []).push(e); });
    edges.forEach(function (e) {
      if (e.used) return;
      d += "M" + e[0] + " " + e[1];
      for (var next = e; next;) {
        next.used = true;
        d += edge(next);
        next = (from[key(next[4], next[5])] || []).filter(function (o) { return !o.used; })[0];
      }
      d += "Z";
    });
    return d;
  }

  // The frames of a timeline, each a list of what is placed where.
  function timeline(file, r, end, shapes) {
    var frames = [], now = {};
    while (r.at < end) {
      var head = r.u16(), tag = head >> 6, size = head & 63;
      if (size === 63) size = r.u32();
      var next = r.at + size, version = { 2: 1, 22: 2, 32: 3, 83: 4 }[tag];
      if (tag === 0) break;
      if (tag === 1) frames.push(Object.keys(now).sort(function (a, b) { return a - b; }).map(function (d) { return now[d]; }));
      else if (version && shapes) { var id = r.u16(); file.things[id] = shape(r, version); }
      else if (tag === 39 && shapes) { var sprite = r.u16(); r.u16(); file.things[sprite] = { frames: timeline(file, r, next, false) }; }
      else if (tag === 76) { for (var n = r.u16(); n--;) { var of = r.u16(); file.names[r.text()] = of; } }
      else if (tag === 28) delete now[r.u16()];
      else if (tag === 26 || tag === 70) {
        var flags = r.u8(), more = tag === 70 ? r.u8() : 0, depth = r.u16(), old = flags & 1 && now[depth] || { matrix: [1, 0, 0, 1, 0, 0] };
        if (more & 8 || more & 16 && flags & 2) r.text();
        var put = { id: flags & 2 ? r.u16() : old.id, matrix: flags & 4 ? r.matrix() : old.matrix, name: old.name };
        if (flags & 8) {  // a change of color, not used
          r.align();
          var kinds = r.bits(2), wide = r.bits(4), count = (kinds & 1) + (kinds >> 1);
          r.bits(wide * 4 * count);
          r.align();
        }
        if (flags & 16) r.u16();
        if (flags & 32) put.name = r.text();
        now[depth] = put;
      }
      r.at = next;
      r.bit = 0;
    }
    return frames;
  }

  function round(n) { return Math.round(n * 1000) / 1000; }

  return function (bytes) {
    var kind = String.fromCharCode(bytes[0], bytes[1], bytes[2]);
    if (kind !== "CWS" && kind !== "FWS") throw new Error("not a file this can read: " + kind);
    var size = (bytes[4] | bytes[5] << 8 | bytes[6] << 16 | bytes[7] << 24) - 8;
    if (size < 0 || size > 1 << 25) throw new Error("bad size");
    var data = kind === "CWS" ? inflate(bytes, 10, size) : bytes.subarray(8), r = new Reader(data, 0), file = { things: {}, names: {} };
    r.rect();
    r.u16();
    r.u16();
    file.main = { frames: timeline(file, r, data.length, true) };

    function find(name) { return name ? file.things[file.names[name]] : file.main; }
    function color(c) {
      // The game tints these drawings with the HUD color: white becomes that color, black stays dark.
      return (c[0] + c[1] + c[2] > 382 ? "currentColor" : "#041004") + (c[3] < 1 ? '" fill-opacity="' + round(c[3]) : "");
    }
    function draw(thing, n, inside, deep) {
      if (!thing || deep > 8) return "";
      if (thing.parts) return thing.parts.map(function (p) {
        return p.width ? '<path fill="none" stroke-width="' + p.width + '" stroke-linecap="round" stroke="' + color(p.color).split('"')[0] + '" d="' + p.d + '"/>' : '<path fill-rule="evenodd" fill="' + color(p.color) + '" d="' + p.d + '"/>';
      }).join("");
      return (thing.frames[Math.min(n, thing.frames.length - 1)] || []).map(function (p) {
        return '<g transform="matrix(' + p.matrix.map(round).join(" ") + ')">' + draw(file.things[p.id], 0, inside, deep + 1) + (inside && inside[p.name] || "") + "</g>";
      }).join("");
    }
    function box(thing, deep) {
      if (!thing || deep > 8) return null;
      if (thing.parts) return thing.box;
      var all = null;
      (deep ? thing.frames.slice(0, 1) : thing.frames).forEach(function (f) {
        f.forEach(function (p) {
          var b = box(file.things[p.id], deep + 1), m = p.matrix;
          if (b) [[b[0], b[1]], [b[2], b[1]], [b[0], b[3]], [b[2], b[3]]].forEach(function (c) {
            var x = c[0] * m[0] + c[1] * m[2] + m[4], y = c[0] * m[1] + c[1] * m[3] + m[5];
            all = all ? [Math.min(all[0], x), Math.min(all[1], y), Math.max(all[2], x), Math.max(all[3], y)] : [x, y, x, y];
          });
        });
      });
      return all;
    }
    return {
      names: Object.keys(file.names),
      frames: function (name) { var t = find(name); return t && t.frames ? t.frames.length : 0; },
      draw: function (name, n, inside) { return draw(find(name), n || 0, inside, 0); },
      box: function (name) { var b = box(find(name), 0); return b ? [round(b[0]), round(b[1]), round(b[2] - b[0]), round(b[3] - b[1])] : [0, 0, 1, 1]; }
    };
  };
})();
