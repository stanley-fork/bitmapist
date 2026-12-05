<%!
from datetime import timedelta
%>
<style>
.cohort_table {
    width: 1250px !important;
	font-family: sans-serif;
}

.cohort_table .entry {
    width: 6%;
}

.cohort_table td, .cohort_table th {
    padding: 5px 0;
    text-align: center;
    border-right: 1px solid #aaa;
}

.cohort_table td {
    border-bottom: 1px solid #aaa;
}



.cohort_table .date {
    display: inline-block;
    width: 125px;
}

.cohort_table .total_count {
    display: inline-block;
    width: 50px;
}

.cohort_table td.avg_row {
    border-top: 1px solid #aaa !important;
}

/* The chart colour; hosts can set --cohort-series on :root. */
.cohort_viz {
    margin: 0 0 20px;
    font: 13px/18px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    color: #202020;
}

/* Admin pages often set a font on every div; keep the charts' own. */
.cohort_viz :where(div, span, p, h3, label, select, table, th, td) {
    font-family: inherit;
    font-size: inherit;
    color: inherit;
}

.cohort_viz summary {
    cursor: pointer;
    padding: 4px 0;
    font-size: 14px;
    font-weight: 600;
}

.cohort_charts {
    margin-top: 10px;
}

.cohort_chart_row {
    display: flex;
    flex-wrap: wrap;
    gap: 20px;
}

.cohort_chart {
    position: relative;
    flex: 1 1 520px;
    max-width: 615px;
    padding: 14px 16px 10px;
    background: #fff;
    border: 1px solid #eee;
    border-radius: 12px;
}

.cohort_chart_head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
}

.cohort_chart h3 {
    margin: 0;
    font-size: 14px;
    font-weight: 600;
}

.cohort_chart label {
    font-size: 12px;
    color: #666;
}

.cohort_chart select {
    height: 28px;
    margin-left: 6px;
    padding: 0 28px 0 8px;
    border: 1px solid #d3d3d3;
    border-radius: 6px;
    appearance: none;
    background: #fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12'%3E%3Cpath d='M3 4.5l3 3 3-3' fill='none' stroke='%23666' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") no-repeat right 8px center;
    color: #202020;
    font-size: 12px;
}

.cohort_chart_sub {
    margin: 2px 0 8px;
    font-size: 12px;
    color: #666;
}

.cohort_legend {
    display: flex;
    gap: 16px;
    margin: 0 0 4px;
    font-size: 12px;
    color: #666;
}

.cohort_chart svg {
    display: block;
    width: 100%;
    height: auto;
    overflow: visible;
}

.cohort_chart svg:focus-visible,
.cohort_chart select:focus-visible,
.cohort_compare tr:focus-visible {
    outline: 2px solid #666;
    outline-offset: 2px;
}

.cohort_chart svg text {
    font-size: 11px;
    fill: #666;
    font-variant-numeric: tabular-nums;
}

.cohort_compare {
    width: fit-content;
    max-width: 100%;
    margin-bottom: 20px;
}

.cohort_compare table {
    border-collapse: collapse;
    font-size: 12px;
}

.cohort_compare tr {
    cursor: pointer;
    border-top: 1px solid #eee;
}

.cohort_compare tr:hover {
    background: #f2efed;
}

.cohort_compare th,
.cohort_compare td {
    padding: 8px 40px 8px 0;
    text-align: left;
    vertical-align: top;
    font-weight: normal;
}

.cohort_compare th {
    width: 90px;
    font-weight: 600;
}

.cohort_compare strong {
    display: block;
    font-size: 14px;
    font-variant-numeric: tabular-nums;
}

.cohort_compare span,
.cohort_compare .cohort_compare_note {
    color: #666;
}

.cohort_compare .cohort_noise strong {
    color: #666;
    font-weight: normal;
}

.cohort_key_line,
.cohort_key_band {
    display: inline-block;
    width: 14px;
    margin-right: 6px;
    vertical-align: middle;
}

.cohort_key_line {
    border-top: 2px solid var(--cohort-series, #257de0);
}

.cohort_key_band {
    height: 10px;
    background: var(--cohort-series, #257de0);
    opacity: 0.15;
}

.cohort_svg_grid { stroke: #eee; }
.cohort_svg_axis { stroke: #d3d3d3; }
.cohort_svg_line { fill: none; stroke: var(--cohort-series, #257de0); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.cohort_svg_dot { fill: var(--cohort-series, #257de0); stroke: #fff; stroke-width: 2; }
.cohort_svg_band { fill: var(--cohort-series, #257de0); fill-opacity: 0.15; }
.cohort_svg_window { fill: var(--cohort-series, #257de0); fill-opacity: 0.08; }
.cohort_svg_window_prev { fill: #000; fill-opacity: 0.04; }

.cohort_table td.in_progress {
    opacity: 0.45;
    font-style: italic;
}

.cohort_footer {
    padding-top: 20px;
}

.cohort_footer span {
    margin-left: 12px;
    color: #666;
}

.cohort_chart_empty {
    padding: 40px 0;
    text-align: center;
    font-size: 12px;
    color: #666;
}

.cohort_tip {
    position: absolute;
    display: none;
    pointer-events: none;
    padding: 6px 8px;
    background: #fff;
    border: 1px solid #eee;
    border-radius: 6px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.1);
    font-size: 12px;
    white-space: nowrap;
}

.cohort_tip strong {
    display: block;
    font-size: 14px;
}

.cohort_tip span {
    display: block;
    color: #666;
}
</style>

<div class="cohort_results" data-cohort-results="cohort">

<%doc>
    The Visualize section stays hidden until the script below runs, so pages
    without JS just show the table. It charts the same rows as the table,
    passed as JSON.
</%doc>
<details class="cohort_viz" hidden>
    <summary>Visualize</summary>
    <div class="cohort_charts"></div>
</details>
<script type="application/json" class="cohort_chart_data">${ chart_json | n }</script>


<table class="cohort_table" cellpadding="0" cellspacing="0">
    <tr>
        <th width="200"></th>
        %for i in range(0, num_of_rows+1):
            <th class="entry">${ i }</th>
        %endfor
    </tr>

    %for row_index, row_data in enumerate(dates_data):
        <tr>
            <td>
                <div class="date">
                    %if time_group == 'months':
                        ${ row_data[0].strftime('%d %b') }
                    %elif time_group == 'weeks':
                        ## Rows are ISO weeks, so name them by ISO number and Monday.
                        Week ${ row_data[0].isocalendar()[1] }, ${ (row_data[0] - timedelta(days=row_data[0].weekday())).strftime('%d %b') }
                    %elif time_group == 'years':
                        ${ row_data[0].strftime('%Y') }
                    %else:
                        ${ row_data[0].strftime('%d %b, %Y') }
                    %endif
                </div>

                ## Total count
                <div class="total_count">${ row_data[1] }</div>
            </td>

            %for i in range(2, num_of_rows+3):
                <%
                data_entry = row_data[i]
                in_progress = i - 2 >= complete[row_index]
                %>

                ## '' denotes no entry
                %if data_entry != '':
                    %if as_percent:
                        <%
                        color = 'hsla(200, 100%%, 0%%, %s);' % (round(float(data_entry/100)+0.5, 1))
                        %>
                        <td class="${ 'in_progress' if in_progress else '' }" title="${ 'In progress' if in_progress else '' }" style="background-color: hsla(200, 80%, 50%, ${ round(float(data_entry/100), 1) }); color: ${ color }">
                            ${ round(data_entry, 2) }%
                        </td>
                    %else:
                        <td class="${ 'in_progress' if in_progress else '' }" title="${ 'In progress' if in_progress else '' }">
                            ${ int(data_entry) }
                        </td>
                    %endif
                %else:
                    <td></td>
                %endif
            %endfor
        </tr>
    %endfor

    <tr>
        <td class="avg_row"></td>
        ## The charts' averages: finished periods only. None means nothing
        ## measured yet, which isn't the same as 0%.
        %for average in averages:
            <td class="avg_row">
                %if average is not None and as_percent:
                    ${ round(average, 2) }%
                %elif average is not None:
                    ${ int(average) }
                %endif
            </td>
        %endfor
    </tr>
</table>

<div class="cohort_footer">
    <a href="#" target="_blank" onclick="var u = new URL(location.href); u.searchParams.set('export_csv', '1'); u.hash = ''; this.href = u.toString();">Export as CSV</a>
    <span>Faded cells are periods still in progress; the average row leaves them out.</span>
</div>

<script>
(function () {
    var SVG_NS = 'http://www.w3.org/2000/svg';
    var W = 580, H = 250, M = {top: 10, right: 14, bottom: 26, left: 46};

    function svgEl(tag, attrs, parent) {
        var node = document.createElementNS(SVG_NS, tag);
        Object.keys(attrs).forEach(function (k) { node.setAttribute(k, attrs[k]); });
        if (parent) { parent.appendChild(node); }
        return node;
    }

    function htmlEl(tag, className, text, parent) {
        var node = document.createElement(tag);
        if (className) { node.className = className; }
        if (text !== null && text !== undefined) { node.textContent = text; }
        if (parent) { parent.appendChild(node); }
        return node;
    }

    // x positions for `n` evenly spaced points across the plot.
    function xPositions(n) {
        var width = W - M.left - M.right, xs = [];
        for (var i = 0; i < n; i++) {
            xs.push(n === 1 ? M.left + width / 2 : M.left + (i * width) / (n - 1));
        }
        return xs;
    }

    // A line through the given points; `null` y values break it.
    function linePath(xs, ys) {
        var d = '', pen = false;
        ys.forEach(function (y, i) {
            if (y === null) { pen = false; return; }
            d += (pen ? 'L' : 'M') + xs[i].toFixed(1) + ' ' + y.toFixed(1);
            pen = true;
        });
        return d;
    }

    // Markers on every point when there's room, and always on points with no
    // neighbour: a line can't draw them, so they'd vanish otherwise.
    function dots(svg, xs, ys, all) {
        ys.forEach(function (y, i) {
            var alone = (i === 0 || ys[i - 1] === null) && (i === ys.length - 1 || ys[i + 1] === null);
            if (y !== null && (all || alone)) {
                svgEl('circle', {cx: xs[i], cy: y, r: 4, 'class': 'cohort_svg_dot'}, svg);
            }
        });
    }

    function render(container, data) {
        var unit = data.unit, rows = data.rows, periods = data.average.length;

        // Counts are whole for one cohort, but averages and changes of them aren't.
        function count(v) {
            return Number.isInteger(v) ? v.toLocaleString() : v.toFixed(1);
        }

        function fmt(v) {
            return data.percent ? v.toFixed(1) + '%' : count(v);
        }

        function fmtDelta(d) {
            return (d < 0 ? '−' : '+') + (data.percent ? Math.abs(d).toFixed(1) + ' pp' : count(Math.abs(d)));
        }

        function periodName(k) {
            return unit + ' ' + k;
        }

        // A y-axis from 0 to a round number at or above `max`, with 3-6 ticks.
        function yAxis(max) {
            max = Math.max(max, 1);
            var raw = max / 4, p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
            var step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
            var top = Math.ceil(max / step) * step;
            if (data.percent && top > 100) { top = 100; step = 25; }
            var ticks = [];
            for (var v = 0; v <= top + step / 1000; v += step) { ticks.push(Math.round(v * 100) / 100); }
            return {
                ticks: ticks,
                y: function (value) { return H - M.bottom - (value / top) * (H - M.top - M.bottom); }
            };
        }

        function frame(svg, axis, xs, xLabels) {
            axis.ticks.forEach(function (t) {
                var y = axis.y(t);
                svgEl('line', {x1: M.left, x2: W - M.right, y1: y, y2: y,
                    'class': t === 0 ? 'cohort_svg_axis' : 'cohort_svg_grid'}, svg);
                svgEl('text', {x: M.left - 8, y: y + 4, 'text-anchor': 'end'}, svg).textContent =
                    data.percent ? t + '%' : t >= 10000 ? (t / 1000) + 'K' : t.toLocaleString();
            });
            var every = Math.max(1, Math.ceil(xs.length / 7));
            xs.forEach(function (x, i) {
                if (i % every === 0) {
                    svgEl('text', {x: x, y: H - 6, 'text-anchor': 'middle'}, svg).textContent = xLabels[i];
                }
            });
        }

        // Crosshair + tooltip that snap to the nearest x. `describe(i, tip)`
        // fills the tooltip and returns the highlighted point's y (or null).
        function addHover(card, svg, xs, describe, onPick) {
            var cross = svgEl('line', {y1: M.top, y2: H - M.bottom, 'class': 'cohort_svg_axis', visibility: 'hidden'}, svg);
            var dot = svgEl('circle', {r: 5, 'class': 'cohort_svg_dot', visibility: 'hidden'}, svg);
            var hit = svgEl('rect', {x: M.left - 10, y: 0, width: W - M.left - M.right + 20, height: H, fill: 'transparent'}, svg);
            // Lives next to the svg, so redrawing a chart also drops its tooltip.
            var tip = htmlEl('div', 'cohort_tip', null, svg.parentNode);
            var current = -1;

            function show(i) {
                current = Math.max(0, Math.min(xs.length - 1, i));
                var x = xs[current];
                cross.setAttribute('x1', x);
                cross.setAttribute('x2', x);
                cross.setAttribute('visibility', 'visible');
                tip.textContent = '';
                var y = describe(current, tip);
                dot.setAttribute('visibility', y === null ? 'hidden' : 'visible');
                if (y !== null) {
                    dot.setAttribute('cx', x);
                    dot.setAttribute('cy', y);
                }
                tip.style.display = 'block';
                var box = svg.getBoundingClientRect(), cardBox = card.getBoundingClientRect();
                var px = box.left - cardBox.left + (x * box.width) / W;
                var left = px + 14;
                if (left + tip.offsetWidth > card.clientWidth) { left = px - 14 - tip.offsetWidth; }
                tip.style.left = Math.max(0, Math.min(left, card.clientWidth - tip.offsetWidth)) + 'px';
                tip.style.top = (box.top - cardBox.top + 8) + 'px';
            }

            function hide() {
                cross.setAttribute('visibility', 'hidden');
                dot.setAttribute('visibility', 'hidden');
                tip.style.display = 'none';
            }

            function nearest(clientX) {
                var box = svg.getBoundingClientRect(), x = ((clientX - box.left) * W) / box.width, best = 0;
                xs.forEach(function (xi, i) {
                    if (Math.abs(xi - x) < Math.abs(xs[best] - x)) { best = i; }
                });
                return best;
            }

            hit.addEventListener('pointermove', function (e) { show(nearest(e.clientX)); });
            hit.addEventListener('pointerleave', hide);
            svg.setAttribute('tabindex', '0');
            svg.addEventListener('focus', function () { show(current < 0 ? xs.length - 1 : current); });
            svg.addEventListener('blur', hide);
            svg.addEventListener('keydown', function (e) {
                if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
                    show(current + (e.key === 'ArrowLeft' ? -1 : 1));
                    e.preventDefault();
                } else if (e.key === 'Enter' && onPick && current >= 0) {
                    onPick(current);
                }
            });
            if (onPick) {
                hit.style.cursor = 'pointer';
                hit.addEventListener('click', function (e) { onPick(nearest(e.clientX)); });
            }
        }

        function complete(row, k) {
            return k < row.complete && row.values[k] !== null;
        }

        function card(parent, className, title) {
            var node = htmlEl('div', 'cohort_chart ' + className, null, parent);
            var head = htmlEl('div', 'cohort_chart_head', null, node);
            htmlEl('h3', null, title, head);
            return {node: node, head: head};
        }

        function newSvg(parent, label) {
            return svgEl('svg', {viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': label}, parent);
        }

        // "Are newer cohorts doing better?" as numbers: for a few key periods,
        // the newest cohorts that finished it against the ones just before.
        function comparePanel(pick) {
            var c = card(container, 'cohort_compare', 'Newest vs previous cohorts');
            htmlEl('p', 'cohort_chart_sub', 'Each row: the newest ' + data.window +
                ' cohorts that finished that ' + unit.toLowerCase() + ', against the ' + data.window +
                ' before them. Click a row to chart it.', c.node);
            var table = htmlEl('table', null, null, c.node);
            data.key_periods.forEach(function (k) {
                var row = data.compare[k], tr = htmlEl('tr', null, null, table);
                htmlEl('th', null, periodName(k), tr);
                if (row.note) {
                    htmlEl('td', 'cohort_compare_note', row.note, tr).colSpan = 3;
                } else {
                    [['newest', row.recent], ['previous', row.previous]].forEach(function (side) {
                        var td = htmlEl('td', null, null, tr);
                        htmlEl('strong', null, fmt(side[1].mean), td);
                        htmlEl('span', null, side[0] + ' · ' + side[1].from + ' – ' + side[1].to, td);
                    });
                    var td = htmlEl('td', 'cohort_delta' + (row.noise ? ' cohort_noise' : ''), null, tr);
                    htmlEl('strong', null, fmtDelta(row.delta), td);
                    htmlEl('span', null, row.noise ? 'within noise' : 'change', td);
                }
                tr.tabIndex = 0;
                tr.title = 'Chart ' + periodName(k).toLowerCase() + ' by cohort';
                tr.addEventListener('click', function () { pick(k); });
                tr.addEventListener('keydown', function (e) { if (e.key === 'Enter') { pick(k); } });
            });
        }

        // One period across cohort start dates, with the two compared windows shaded.
        function trendChart(parent) {
            var c = card(parent, 'cohort_chart_trend', data.percent ? 'Retention by cohort' : 'Returning people by cohort');
            var label = htmlEl('label', null, 'Period ', c.head);
            var picker = htmlEl('select', null, null, label);
            for (var k = 0; k < periods; k++) {
                htmlEl('option', null, periodName(k), picker).value = k;
            }
            picker.value = data.key_periods[0];
            var sub = htmlEl('p', 'cohort_chart_sub', null, c.node);
            var plot = htmlEl('div', null, null, c.node);

            function drawPeriod() {
                var k = Number(picker.value), compare = data.compare[k];
                plot.textContent = '';
                sub.textContent = compare.note
                    ? compare.note + ', so there is nothing to shade. Periods still in progress are left out.'
                    : 'Shaded: the newest ' + data.window + ' cohorts that finished it, and the ' +
                      data.window + ' before. Periods still in progress are left out.';
                var ys = rows.map(function (row) { return complete(row, k) ? row.values[k] : null; });
                if (ys.every(function (y) { return y === null; })) {
                    htmlEl('div', 'cohort_chart_empty', 'No finished cohort has data for ' + periodName(k).toLowerCase() + ' yet.', plot);
                    return;
                }
                var svg = newSvg(plot, (data.percent ? 'Retention' : 'Returning people') + ' in ' + periodName(k).toLowerCase() + ' by cohort');
                var axis = yAxis(Math.max.apply(null, ys.filter(function (y) { return y !== null; })));
                var xs = xPositions(rows.length);
                var step = rows.length > 1 ? xs[1] - xs[0] : 20;
                if (!compare.note) {
                    var finished = [];
                    rows.forEach(function (row, i) { if (k < row.complete) { finished.push(i); } });
                    [['cohort_svg_window_prev', finished.slice(-2 * data.window, -data.window)],
                     ['cohort_svg_window', finished.slice(-data.window)]].forEach(function (w) {
                        var x0 = Math.max(M.left, xs[w[1][0]] - step / 2);
                        var x1 = Math.min(W - M.right, xs[w[1][w[1].length - 1]] + step / 2);
                        svgEl('rect', {x: x0, y: M.top, width: x1 - x0, height: H - M.top - M.bottom, 'class': w[0]}, svg);
                    });
                }
                frame(svg, axis, xs, rows.map(function (row) { return row.short; }));
                var py = ys.map(function (y) { return y === null ? null : axis.y(y); });
                svgEl('path', {d: linePath(xs, py), 'class': 'cohort_svg_line'}, svg);
                dots(svg, xs, py, rows.length <= 40);
                addHover(c.node, svg, xs, function (i, tip) {
                    var row = rows[i], v = ys[i], when = 'in ' + periodName(k).toLowerCase();
                    htmlEl('span', null, row.label, tip);
                    if (v === null) {
                        htmlEl('strong', null, k >= row.complete ? 'In progress' : 'No data', tip);
                        return null;
                    }
                    htmlEl('strong', null, fmt(v), tip);
                    htmlEl('span', null, data.percent
                        ? Math.round((v * row.size) / 100).toLocaleString() + ' of ' + row.size.toLocaleString() + ' people ' + when
                        : 'of ' + row.size.toLocaleString() + ' in the cohort, ' + when, tip);
                    return py[i];
                });
            }

            picker.addEventListener('change', drawPeriod);
            drawPeriod();
            return function (k) {
                picker.value = k;
                drawPeriod();
            };
        }

        // The average curve by period since the cohort started, with the
        // middle half of cohorts around it.
        function curveChart(parent, pick) {
            // When every cohort starts at 100% (e.g. "active, then active"),
            // period 0 says nothing and squashes the rest of the curve.
            var starts = rows.filter(function (row) { return complete(row, 0); });
            var first = data.percent && periods > 1 && starts.length &&
                starts.every(function (row) { return row.values[0] >= 99.999; }) ? 1 : 0;
            var ks = [];
            for (var k = first; k < periods; k++) { ks.push(k); }

            var c = card(parent, 'cohort_chart_curve', data.percent ? 'Retention curve' : 'Returning people curve');
            htmlEl('p', 'cohort_chart_sub', 'Average of finished periods' +
                (first ? ', from ' + periodName(1).toLowerCase() + ' (' + periodName(0).toLowerCase() + ' is always 100%).' : '.'),
                c.node);
            var legend = htmlEl('div', 'cohort_legend', null, c.node);
            [['cohort_key_line', 'Average'], ['cohort_key_band', 'Middle half of cohorts']].forEach(function (key) {
                var item = htmlEl('span', null, null, legend);
                htmlEl('i', key[0], null, item);
                item.appendChild(document.createTextNode(key[1]));
            });

            var avg = ks.map(function (k) { return data.average[k]; });
            var bands = ks.map(function (k) { return data.spread[k]; });
            var values = avg.filter(function (v) { return v !== null; });
            bands.forEach(function (b) { if (b) { values.push(b[1]); } });
            if (!values.length) {
                htmlEl('div', 'cohort_chart_empty', 'No finished periods with data yet.', c.node);
                return;
            }
            var svg = newSvg(c.node, 'Average retention by ' + unit.toLowerCase() + ' since the cohort started');
            var axis = yAxis(Math.max.apply(null, values));
            var xs = xPositions(ks.length);
            frame(svg, axis, xs, ks.map(function (k) { return String(k); }));
            // One band polygon per run of periods that have quartiles.
            var run = [];
            bands.concat([null]).forEach(function (b, i) {
                if (b) { run.push(i); return; }
                if (run.length === 1) {
                    // One period can't make an area; draw its interval as a narrow bar.
                    var j = run[0];
                    svgEl('rect', {x: xs[j] - 4, y: axis.y(bands[j][1]), width: 8,
                        height: axis.y(bands[j][0]) - axis.y(bands[j][1]), 'class': 'cohort_svg_band'}, svg);
                    run = [];
                } else if (run.length) {
                    var top = run.map(function (j) { return xs[j].toFixed(1) + ' ' + axis.y(bands[j][1]).toFixed(1); });
                    var bottom = run.slice().reverse().map(function (j) { return xs[j].toFixed(1) + ' ' + axis.y(bands[j][0]).toFixed(1); });
                    svgEl('path', {d: 'M' + top.concat(bottom).join('L') + 'Z', 'class': 'cohort_svg_band'}, svg);
                    run = [];
                }
            });
            var py = avg.map(function (v) { return v === null ? null : axis.y(v); });
            svgEl('path', {d: linePath(xs, py), 'class': 'cohort_svg_line'}, svg);
            dots(svg, xs, py, ks.length <= 25);
            addHover(c.node, svg, xs, function (i, tip) {
                var k = ks[i], n = rows.filter(function (row) { return complete(row, k); }).length;
                htmlEl('span', null, periodName(k), tip);
                if (avg[i] === null) {
                    htmlEl('strong', null, 'No data yet', tip);
                    return null;
                }
                htmlEl('strong', null, fmt(avg[i]) + ' average', tip);
                if (bands[i]) {
                    htmlEl('span', null, 'Middle half: ' + fmt(bands[i][0]) + ' to ' + fmt(bands[i][1]), tip);
                }
                htmlEl('span', null, 'From ' + n + ' of ' + rows.length + ' cohorts', tip);
                htmlEl('span', null, 'Click to chart it by cohort', tip);
                return py[i];
            }, function (i) { pick(ks[i]); });
        }

        var setPeriod;
        var pick = function (k) { setPeriod(k); };
        comparePanel(pick);
        var row = htmlEl('div', 'cohort_chart_row', null, container);
        setPeriod = trendChart(row);
        curveChart(row, pick);
    }

    // Initialise every fragment on the page that isn't yet, rather than
    // relying on document.currentScript, which is null when a host injects
    // the HTML with jQuery or similar.
    document.querySelectorAll('.cohort_results:not([data-ready])').forEach(function (root) {
        root.setAttribute('data-ready', '1');
        var data = JSON.parse(root.querySelector('.cohort_chart_data').textContent);
        var viz = root.querySelector('.cohort_viz');
        var STORAGE_KEY = 'bitmapist.cohort.visualize';
        var drawn = false;

        function draw() {
            if (viz.open && !drawn) {
                drawn = true;
                render(viz.querySelector('.cohort_charts'), data);
            }
        }
        viz.hidden = false;
        viz.addEventListener('toggle', function () {
            try {
                window.localStorage.setItem(STORAGE_KEY, viz.open ? '1' : '0');
            } catch (e) { /* storage blocked: the toggle still works */ }
            draw();
        });
        try {
            viz.open = window.localStorage.getItem(STORAGE_KEY) === '1';
        } catch (e) { /* storage blocked */ }
        draw();
    });
})();
</script>

</div>
