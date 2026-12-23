"""Reusable inline-SVG place plot with P1 at the top and DNF markers."""

from __future__ import annotations

REVIEW_SVG_PLACE_JS = r"""
(function () {
  function buildPlaceLegend(palette, esc) {
    const items = [
      { name: "Grid", color: palette.accent, round: false },
      { name: "Finish", color: palette.green, round: true },
      { name: "DNF", color: palette.red, round: false },
    ];
    return (
      '<div class="chart-legend">' +
      items
        .map((item) => {
          const cls = item.round ? "legend-swatch legend-dot" : "legend-swatch";
          return (
            '<span class="legend-item"><span class="' + cls + '" style="background:' +
            item.color + '"></span><span>' + esc(item.name) + "</span></span>"
          );
        })
        .join("") +
      "</div>"
    );
  }

  function mountInteractivePlacePlot(host, opts, helpers) {
    const { svgEl } = window.REVIEW_SVG;
    const {
      categories, gridValues, finishValues, dnfFlags, yMax,
      yAxisLabel, xAxisLabel, categoryMeta, caption, emptyHint, onSelectCategory,
      activeIndex,
    } = opts;
    const palette = helpers.getThemePalette();
    const esc = helpers.escapeHtml;
    const isPhone = window.innerWidth <= 520;
    // Phone viewBox stays near CSS pixels so axis labels remain readable.
    const width = isPhone ? 380 : 760;
    const height = isPhone ? 274 : 275;
    const padL = isPhone ? 42 : 52, padR = isPhone ? 36 : 58, padT = 16;
    // Two-line phone ticks keep "12 cars" from colliding with the next date.
    const padB = isPhone ? 60 : 46;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;
    const placeMax = Math.max(2, Number(yMax) || 16);
    const domainMin = 0.55;
    const domainMax = placeMax + 0.45;
    const ySpan = domainMax - domainMin;
    const midTick = Math.max(2, Math.floor((1 + placeMax) / 2));
    const ticks = [1, midTick, placeMax].filter((v, i, all) => all.indexOf(v) === i);

    const xFor = (i) =>
      categories.length <= 1 ? padL + plotW / 2 : padL + (i / (categories.length - 1)) * plotW;
    // Lower places sit higher: P1 is at the top of the axis.
    const yFor = (place) => padT + ((place - domainMin) / ySpan) * plotH;

    host.innerHTML =
      buildPlaceLegend(palette, esc) +
      '<div class="svg-slot"></div>' +
      '<div class="hover-strip" role="status" aria-live="polite"></div>' +
      (caption ? '<div class="chart-caption">' + esc(caption) + "</div>" : "");

    const slot = host.querySelector(".svg-slot");
    const strip = host.querySelector(".hover-strip");
    const defaultHint = emptyHint || (isPhone
      ? "Tap a race to read grid, finish, and notes."
      : "Hover a race to read grid, finish, and notes.");
    strip.innerHTML = "<span>" + esc(defaultHint) + "</span>";

    const svg = svgEl("svg", {
      viewBox: "0 0 " + width + " " + height,
      class: "chart-svg",
      role: "img",
      "aria-label": (yAxisLabel || "Place") + " by " + (xAxisLabel || "Race session"),
    });

    ticks.forEach((place) => {
      const y = yFor(place);
      svg.appendChild(svgEl("line", {
        x1: padL, y1: y.toFixed(1), x2: width - padR, y2: y.toFixed(1),
        stroke: palette.grid, "stroke-dasharray": "3 3",
      }));
      svg.appendChild(svgEl("text", {
        x: padL - 8, y: (y + 4).toFixed(1), "text-anchor": "end",
        "font-size": isPhone ? 11 : 10.5, fill: palette.textMuted,
      }, "P" + place));
    });

    svg.appendChild(svgEl("line", { x1: padL, y1: padT, x2: padL, y2: padT + plotH, stroke: palette.border }));
    svg.appendChild(svgEl("line", { x1: padL, y1: padT + plotH, x2: width - padR, y2: padT + plotH, stroke: palette.border }));

    const yMid = padT + plotH / 2;
    svg.appendChild(svgEl("text", {
      x: 12, y: yMid.toFixed(1), transform: "rotate(-90 12 " + yMid.toFixed(1) + ")",
      "text-anchor": "middle", "font-size": isPhone ? 11 : 10.5, fill: palette.textMuted,
    }, yAxisLabel || "Place"));
    svg.appendChild(svgEl("text", {
      x: (padL + plotW / 2).toFixed(1), y: height - 6,
      "text-anchor": "middle", "font-size": isPhone ? 11 : 10.5, fill: palette.textMuted,
    }, xAxisLabel || "Race session"));

    const xStep = Math.max(1, Math.ceil(categories.length / (isPhone ? 4 : 8)));
    categories.forEach((cat, i) => {
      if (i % xStep !== 0 && i !== categories.length - 1) return;
      const anchor = i === 0 ? "start" : i === categories.length - 1 ? "end" : "middle";
      const x = xFor(i).toFixed(1);
      const label = svgEl("text", {
        x, y: padT + plotH + 14,
        "text-anchor": anchor, "font-size": isPhone ? 10 : 10.5, fill: palette.textMuted,
      });
      const parts = String(cat).split(" · ");
      if (isPhone && parts.length > 1) {
        label.appendChild(svgEl("tspan", { x, dy: 0 }, parts[0]));
        label.appendChild(svgEl("tspan", { x, dy: 12 }, parts.slice(1).join(" · ")));
      } else {
        label.textContent = cat;
      }
      svg.appendChild(label);
    });

    function appendSeriesPath(values, color) {
      let d = "", started = false;
      for (let i = 0; i < categories.length; i++) {
        const v = values[i];
        if (v == null) continue;
        const x = xFor(i), y = yFor(v);
        d += (started ? " L " : "M ") + x.toFixed(1) + " " + y.toFixed(1);
        started = true;
      }
      if (d) {
        svg.appendChild(svgEl("path", {
          d, fill: "none", stroke: color, "stroke-width": 2.3,
        }));
      }
    }

    appendSeriesPath(gridValues, palette.accent);
    appendSeriesPath(finishValues, palette.green);

    categories.forEach((_, i) => {
      const grid = gridValues[i];
      const finish = finishValues[i];
      const dnf = !!(dnfFlags && dnfFlags[i]);
      if (grid != null) {
        svg.appendChild(svgEl("rect", {
          x: (xFor(i) - 3.6).toFixed(1), y: (yFor(grid) - 3.6).toFixed(1),
          width: 7.2, height: 7.2,
          fill: dnf ? palette.red : palette.accent,
          stroke: palette.surface, "stroke-width": 1.2,
        }));
        if (dnf) {
          svg.appendChild(svgEl("text", {
            x: xFor(i).toFixed(1), y: (yFor(grid) + 16).toFixed(1),
            "text-anchor": "middle", "font-size": isPhone ? 11 : 10, "font-weight": 700, fill: palette.red,
          }, "DNF"));
        }
      }
      if (finish != null) {
        svg.appendChild(svgEl("circle", {
          cx: xFor(i).toFixed(1), cy: yFor(finish).toFixed(1), r: 3.6,
          fill: palette.green, stroke: palette.surface, "stroke-width": 1.2,
        }));
      }
    });

    const guide = svgEl("line", {
      x1: padL, y1: padT, x2: padL, y2: padT + plotH,
      stroke: palette.border, "stroke-width": 1.5, visibility: "hidden",
    });
    svg.appendChild(guide);

    function setHover(idx) {
      if (idx === null) {
        guide.setAttribute("visibility", "hidden");
        strip.innerHTML = "<span>" + esc(defaultHint) + "</span>";
        return;
      }
      const gx = xFor(idx).toFixed(1);
      guide.setAttribute("x1", gx);
      guide.setAttribute("x2", gx);
      guide.setAttribute("visibility", "visible");
      const parts = ['<strong style="color:var(--text)">' + esc(categories[idx]) + "</strong>"];
      if (gridValues[idx] != null) {
        parts.push(
          '<span style="color:var(--text)"><span style="color:' + palette.accent +
          ';font-weight:600">Grid:</span> P' + esc(gridValues[idx]) + "</span>"
        );
      }
      if (dnfFlags && dnfFlags[idx]) {
        parts.push(
          '<span style="color:var(--text)"><span style="color:' + palette.red +
          ';font-weight:600">Finish:</span> DNF</span>'
        );
      } else if (finishValues[idx] != null) {
        parts.push(
          '<span style="color:var(--text)"><span style="color:' + palette.green +
          ';font-weight:600">Finish:</span> P' + esc(finishValues[idx]) + "</span>"
        );
      }
      if (categoryMeta && categoryMeta[idx]) {
        parts.push('<span class="muted hover-note">' + esc(categoryMeta[idx]) + "</span>");
      }
      strip.innerHTML = parts.join("");
    }

    const colW = categories.length > 1 ? plotW / (categories.length - 1) : plotW;
    categories.forEach((_, i) => {
      const x = xFor(i);
      const hit = svgEl("rect", {
        x: Math.max(padL, x - colW / 2).toFixed(1), y: padT,
        width: colW.toFixed(1), height: plotH, fill: "transparent",
        style: onSelectCategory ? "cursor:pointer" : "cursor:default",
      });
      hit.addEventListener("mouseenter", () => setHover(i));
      hit.addEventListener("focus", () => setHover(i));
      hit.addEventListener("click", () => {
        setHover(i);
        if (onSelectCategory) onSelectCategory(i);
      });
      svg.appendChild(hit);
    });

    svg.addEventListener("mouseleave", () => setHover(null));
    slot.appendChild(svg);
    if (activeIndex != null && activeIndex >= 0 && activeIndex < categories.length) {
      setHover(activeIndex);
    }
  }

  window.REVIEW_SVG = Object.assign(window.REVIEW_SVG || {}, {
    mountInteractivePlacePlot,
  });
})();
""".strip()
