"use strict";
// Drawings of a power armor and a robot, for as long as their models aren't there. Seen from the front, so the right
// side is on the left. "state" has "on" or "hurt" for a part: head, body, rarm, larm, rleg or lleg.
window.Figures = (function () {
  var part = function (d, state) { return '<path class="p ' + (state || "") + '" d="' + d + '"/>'; };
  var line = function (d) { return '<path class="l" d="' + d + '"/>'; };
  var mirror = function (body) { return '<g transform="translate(200 0) scale(-1 1)">' + body + "</g>"; };
  var figure = function (body) { return '<svg class="figure" viewBox="0 0 200 410">' + body + "</svg>"; };

  function powerLeg(s) {
    return part("M74 204L98 206L97 262L92 300L66 300L64 250Z", s) + part("M62 304L94 304L95 372L58 372L56 330Z", s) + part("M54 376L96 376L98 404L40 404L44 388Z", s) + line("M66 316H92M62 340H94M70 222H96");
  }
  function powerArm(s) {
    return part("M50 70C22 66 6 84 8 116L44 128L58 96Z", s) + part("M14 132L42 136L44 176L20 178Z", s) + part("M12 184L48 182L50 240L16 244Z", s) + part("M18 248L46 246L48 272L36 284L22 276Z", s) + line("M16 100L48 110M18 204H48M18 220H49");
  }
  function robotArm(s) {
    return part("M48 104C30 104 22 116 24 134L50 138Z", s) + part("M26 142L48 144L46 198L30 198Z", s) + part("M22 202H54L56 250H20Z", s) + part("M22 254L32 254L30 288L18 278ZM44 254L54 254L58 278L46 288Z", s) + line("M24 218H54M23 234H55");
  }
  function robotLeg(s) {
    return part("M66 262H96V300H64Z", s) + part("M62 304H97L99 366H56Z", s) + part("M52 370H100V396H44Z", s) + line("M62 322H97M60 344H98");
  }

  return {
    power: function (state) {
      return figure(part("M76 52C74 20 88 8 100 8S126 20 124 52L114 66H86Z", state.head) + line("M80 34H120M88 44H112M92 50V64M100 50V64M108 50V64") +
        part("M60 72L84 68H116L140 72L146 118L134 168H66L54 118Z", state.body) + part("M68 172H132L128 200H72Z", state.body) + line("M100 72V166M66 96H92M108 96H134M70 124H92M108 124H130M78 146H122M80 186H120") +
        powerArm(state.rarm) + mirror(powerArm(state.larm)) + powerLeg(state.rleg) + mirror(powerLeg(state.lleg)));
    },
    robot: function (state) {
      return figure(part("M62 74C62 30 80 14 100 14S138 30 138 74Z", state.head) + line("M66 56H134M74 40H126M80 48H120") +
        part("M54 80H146L152 150L140 224H60L48 150Z", state.body) + part("M66 228H134L130 258H70Z", state.body) + line("M70 100H130V136H70ZM78 112H122M78 124H122M62 160H138M66 180H134M70 200H130") +
        robotArm(state.rarm) + mirror(robotArm(state.larm)) + robotLeg(state.rleg) + mirror(robotLeg(state.lleg)));
    }
  };
})();
