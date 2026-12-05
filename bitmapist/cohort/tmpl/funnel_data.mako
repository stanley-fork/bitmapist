<%doc>
    An any-order funnel from get_funnel_data: a table with a row per step.
    Labels and event names are HTML-escaped here, so callers pass them raw.
</%doc>
<%!
def count(value):
    return f"{value:,}"

def share(value):
    if value is None:
        return "—"
    if value in (0, 100):
        return f"{value:g}%"
    # A share that isn't all or nothing never reads as 100% or 0%, which the
    # counts beside it would contradict.
    if value >= 99.95:
        return ">99.9%"
    if value < 0.01:
        return "<0.01%"
    # Late steps are often well under 1%; keep them distinguishable.
    return f"{value:.2f}%" if value < 1 else f"{value:.1f}%"
%>
<style>
/* The bar colour; hosts can set --cohort-series on :root, as for the charts. */
.cohort_funnel {
    box-sizing: border-box;
    max-width: 1000px;
    margin: 0 0 20px;
    padding: 14px 16px 16px;
    background: #fff;
    border: 1px solid #eee;
    border-radius: 12px;
    font: 13px/18px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    color: #202020;
}

/* Admin pages often set a font on every div; keep the funnel's own. */
.cohort_funnel :where(div, span, p, h3, table, th, td, code, strong) {
    font-family: inherit;
    font-size: inherit;
    color: inherit;
}

.cohort_funnel h3 {
    margin: 0;
    font-size: 14px;
    font-weight: 600;
}

.cohort_funnel_headline {
    margin: 6px 0 2px;
    font-size: 16px;
    line-height: 22px;
}

.cohort_funnel_headline strong {
    font-variant-numeric: tabular-nums;
}

.cohort_funnel_note {
    margin: 2px 0 0;
    color: #666;
    font-size: 12px;
}

.cohort_funnel table {
    width: 100%;
    margin-top: 14px;
    border-collapse: collapse;
}

.cohort_funnel th,
.cohort_funnel td {
    padding: 8px 12px 8px 0;
    border-top: 1px solid #eee;
    text-align: left;
    vertical-align: middle;
    font-weight: normal;
}

.cohort_funnel thead th {
    border-top: 0;
    color: #666;
    font-size: 12px;
}

.cohort_funnel .cohort_funnel_num {
    text-align: right;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
}

.cohort_funnel tbody th {
    font-weight: 600;
}

.cohort_funnel tbody th span {
    display: inline-block;
    min-width: 18px;
    color: #666;
    font-weight: normal;
}

.cohort_funnel tbody th code {
    display: block;
    margin-left: 18px;
    color: #666;
    font: 11px/16px ui-monospace, SFMono-Regular, Menlo, monospace;
}

.cohort_funnel_share {
    width: 38%;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
}

.cohort_funnel_bar {
    display: inline-block;
    width: calc(100% - 64px);
    height: 12px;
    margin-right: 8px;
    vertical-align: middle;
    border-radius: 3px;
    background: #f2f2f2;
}

.cohort_funnel_bar span {
    display: block;
    height: 100%;
    border-radius: 3px;
    background: var(--cohort-series, #257de0);
}

/* At least a sliver for anyone left, so a tiny step still shows. */
.cohort_funnel_bar span.cohort_funnel_some {
    min-width: 2px;
}

.cohort_funnel_lost {
    color: #c3392c;
}

.cohort_funnel_empty {
    padding: 40px 0;
    text-align: center;
    font-size: 12px;
    color: #666;
}
</style>
<section class="cohort_funnel" aria-label="Funnel (any order)" data-cohort-results="funnel">
    <h3>Funnel (any order)</h3>
    %if empty is None:
    <p class="cohort_funnel_headline">
        <strong>${ count(matched) }</strong> of ${ count(entrants) } ${ 'entrant' if entrants == 1 else 'entrants' } did ${ 'both steps' if len(rows) == 2 else 'all %d steps' % len(rows) }
        <strong>(${ share(overall) | h })</strong>
    </p>
    %endif
    %if scope:
    <p class="cohort_funnel_note">${ scope | h }</p>
    %endif
    <p class="cohort_funnel_note">${ rule | h }</p>

    %if empty is not None:
    <div class="cohort_funnel_empty">${ empty | h }</div>
    %else:
    <% steps_between = len(rows) > 2 %>
    <table>
        <thead>
            <tr>
                <th scope="col">Step</th>
                <th scope="col" class="cohort_funnel_num">People</th>
                <th scope="col">% of entrants</th>
                %if steps_between:
                <th scope="col" class="cohort_funnel_num">% of previous</th>
                %endif
                <th scope="col" class="cohort_funnel_num">Drop-off</th>
            </tr>
        </thead>
        <tbody>
            %for k, row in enumerate(rows):
            <tr>
                <th scope="row"><span>${ k + 1 }</span>${ row['label'] | h }<code>${ row['event'] | h }</code></th>
                <td class="cohort_funnel_num">${ count(row['count']) }</td>
                <td class="cohort_funnel_share">
                    <span class="cohort_funnel_bar" aria-hidden="true"><span class="${ 'cohort_funnel_some' if row['count'] else '' }" style="width: ${ '%.2f' % (row['of_entrants'] or 0) }%"></span></span>${ share(row['of_entrants']) | h }
                </td>
                %if steps_between:
                <td class="cohort_funnel_num">${ share(row['of_previous']) | h }</td>
                %endif
                <td class="cohort_funnel_num ${ 'cohort_funnel_lost' if row['lost'] else '' }">${ '—' if row['lost'] is None else ('−' + count(row['lost']) if row['lost'] else '0') }</td>
            </tr>
            %endfor
        </tbody>
    </table>
    %endif
</section>
