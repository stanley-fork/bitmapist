<%doc>
    Tom Select 2.3.1 is vendored and inlined (see bitmapist/cohort/tmpl/vendor/)
    rather than loaded from a CDN, so the cohort form makes no third-party
    network calls at runtime and works offline.

    Emitting the library is gated on `include_assets` so a caller that renders
    more than one cohort form on a page (or already loads Tom Select itself)
    can suppress the duplicated CSS/JS by passing include_assets=False on the
    later forms. The small initializer below is always emitted and no-ops if
    the library isn't present.

    Labels, event names, group titles and action_url are HTML-escaped here,
    so callers pass them raw.
</%doc>
%if include_assets:
<style>${ tom_select_css | n }</style>
%endif

<style>
/* Todoist's look (product-libraries-tokens). Hosts can recolour the submit
   button by setting --cohort-primary and --cohort-primary-hover on :root. */
form.cohort_form {
    box-sizing: border-box;
    padding: 16px 20px;
    font: 14px/20px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    color: #202020;
}

/* Admin pages often set a font on every div; keep the form's own. */
.cohort_form :where(div, span, label, dd, input, select) {
    font-family: inherit;
    font-size: inherit;
    color: inherit;
}

.cohort_form dl {
    margin: 0 0 16px;
}

.cohort_form dl:last-child {
    margin-bottom: 0;
}

.cohort_form dd {
    margin: 0;
}

.cohort_form .cohort_query dd {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 8px;
}

.cohort_form .cohort_lead {
    flex: none;
    width: 160px;
}

.cohort_form .cohort_settings {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: 12px 20px;
}

.cohort_form .cohort_settings label {
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 12px;
    line-height: 16px;
    color: #666;
}

.cohort_form select:not(.cohort-event-select),
.cohort_form input[type='date'] {
    box-sizing: border-box;
    height: 32px;
    padding: 0 10px;
    border: 1px solid #d3d3d3;
    border-radius: 6px;
    background-color: #fff;
    color: #202020;
    font-size: 14px;
}

.cohort_form select:not(.cohort-event-select) {
    appearance: none;
    padding-right: 30px;
    background: #fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12'%3E%3Cpath d='M3 4.5l3 3 3-3' fill='none' stroke='%23666' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") no-repeat right 10px center;
}

.cohort_form select:focus-visible,
.cohort_form input:focus-visible {
    outline: 2px solid #666;
    outline-offset: 2px;
}

/* Without JS the event pickers are native multi-selects. */
.cohort_form select.cohort-event-select {
    width: 480px;
    height: 7em;
    border: 1px solid #d3d3d3;
    border-radius: 6px;
}

/* Until Tom Select takes over, draw each picker as its empty control. A host
   page that loads slowly would otherwise paint the whole option list, then
   jump when the control replaces it. */
.cohort_form.cohort_pending select.cohort-event-select {
    box-sizing: border-box;
    width: auto;
    height: 36px;
    overflow: hidden;
    scrollbar-width: none;
    background: #fff;
    color: transparent;
}

/* Browsers style selected options themselves, so hide their text and
   highlight explicitly. */
.cohort_form.cohort_pending select.cohort-event-select optgroup,
.cohort_form.cohort_pending select.cohort-event-select option {
    color: transparent;
}

.cohort_form.cohort_pending select.cohort-event-select option:checked {
    background: #fff linear-gradient(#fff, #fff);
}

/* With JS, Tom Select turns each into a searchable chip input. Its default
   theme draws glossy blue chips; these rules replace that look. */
/* Shared with the pending box above, so the two can't drift apart. */
.cohort_form.cohort_pending select.cohort-event-select,
.cohort_form .ts-wrapper {
    flex: 0 1 640px;
    min-width: 280px;
}

.cohort_form .ts-wrapper .ts-control,
.cohort_form .ts-wrapper.multi.has-items .ts-control {
    align-items: center;
    min-height: 36px;
    padding: 3px 8px;
    border: 1px solid #d3d3d3;
    border-radius: 6px;
    background: #fff;
    box-shadow: none;
}

/* Includes .has-items, whose rule above would otherwise keep the grey border. */
/* The typed search text, which the vendored theme sets to 13px #303030. */
.cohort_form .ts-wrapper .ts-control > input {
    font: inherit;
    color: inherit;
}

.cohort_form .ts-wrapper.focus .ts-control,
.cohort_form .ts-wrapper.multi.has-items.focus .ts-control {
    border-color: #808080;
}

.cohort_form .ts-wrapper.multi .ts-control > .item {
    margin: 2px 0;
    padding: 2px 2px 2px 8px;
    border: 0;
    border-radius: 6px;
    background: rgba(0, 0, 0, 0.05);
    box-shadow: none;
    text-shadow: none;
    color: #202020;
    line-height: 20px;
}

.cohort_form .ts-wrapper.multi .ts-control > .item.active {
    border: 0;
    background: rgba(0, 0, 0, 0.1);
    box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.25);
    color: #202020;
}

.cohort_form .ts-wrapper.plugin-remove_button:not(.rtl) .item .remove,
.cohort_form .ts-wrapper.plugin-remove_button:not(.rtl) .item.active .remove,
.cohort_form .ts-wrapper.plugin-remove_button.rtl .item .remove,
.cohort_form .ts-wrapper.plugin-remove_button.rtl .item.active .remove {
    min-width: 20px;
    margin: 0;
    margin-inline-start: 2px;
    padding: 0 4px;
    border: 0;
    border-radius: 4px;
    color: #666;
    text-align: center;
    text-decoration: none;
}

.cohort_form .ts-wrapper.plugin-remove_button .item .remove:hover {
    background: rgba(0, 0, 0, 0.07);
    color: #1a1a1a;
    text-decoration: none;
}

/* Every chip on a side must match: say so between them. */
.cohort_form .ts-wrapper.multi .ts-control > .item + .item {
    position: relative;
    margin-left: 34px;
}

.cohort_form .ts-wrapper.multi .ts-control > .item + .item::before {
    content: "and";
    position: absolute;
    top: 50%;
    left: -30px;
    width: 26px;
    transform: translateY(-50%);
    font-size: 12px;
    color: #666;
    text-align: center;
    pointer-events: none;
}

.cohort_form .ts-dropdown {
    margin-top: 4px;
    padding: 4px;
    border: 1px solid #eee;
    border-radius: 12px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.1);
    color: #202020;
}

.cohort_form .ts-dropdown .ts-dropdown-content {
    max-height: 360px;
}

.cohort_form .ts-dropdown .option {
    padding: 6px 10px;
    border-radius: 6px;
}

.cohort_form .ts-dropdown .active {
    background: #f2efed;
    color: #202020;
}

.cohort_form .ts-dropdown .highlight {
    background: none;
    font-weight: 600;
}

.cohort_form .ts-dropdown .optgroup:before {
    margin: 4px -4px;
    border-top-color: #eee;
}

.cohort_form .ts-dropdown .optgroup-header {
    padding: 8px 10px 4px;
    background: transparent;
    font-size: 12px;
    font-weight: 600;
    color: #202020;
}

/* An untitled group needs no header; the line above it separates it. */
.cohort_form .ts-dropdown .optgroup-header.cohort_divider {
    display: none;
}

.cohort_form .cohort_option {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 16px;
}

.cohort_form .cohort_option code {
    color: #666;
    font: 12px/16px ui-monospace, SFMono-Regular, Menlo, monospace;
    text-align: right;
    overflow-wrap: anywhere;
}

/* (0,2,2): wins over hosts' `.cohort_form input[type='submit']`. */
form.cohort_form input[type='submit'] {
    height: 32px;
    padding: 0 16px;
    border: 0;
    border-radius: 6px;
    background: var(--cohort-primary, #d33322);
    color: #fff;
    font: 600 14px/20px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    cursor: pointer;
}

form.cohort_form input[type='submit']:hover {
    background: var(--cohort-primary-hover, #c3392c);
}
</style>

<form action="${ action_url | h }" method="GET" class="cohort_form">
    <script>
        (function (script) {
            // Only while the browser parses this form; a host that injects the
            // fragment some other way keeps the native pickers until init.
            var form = script && script.closest('form.cohort_form');
            if (!form) {
                return;
            }
            form.classList.add('cohort_pending');
            // If the init script below never runs, give the native pickers back.
            document.addEventListener('DOMContentLoaded', function () {
                form.classList.remove('cohort_pending');
            });
        })(document.currentScript);
    </script>
    <dl class="cohort_query">
        <dd>
            <label class="cohort_lead" for="${ form_id }-select1">Show me people who</label>
            ${ render_options('select1', selections1, selected1, form_id) }
        </dd>
        <dd>
            <label class="cohort_lead" for="${ form_id }-select2">and then came back to</label>
            ${ render_options('select2', selections2, selected2, form_id) }
        </dd>
    </dl>

    <dl class="cohort_settings">
        <dd>
            <label>Group by
                <select name="time_group">
                    <option value="days" ${ 'selected="selected"' if time_group == 'days' else '' }>Days</option>
                    <option value="weeks" ${ 'selected="selected"' if time_group == 'weeks' else '' }>Weeks</option>
                    <option value="months" ${ 'selected="selected"' if time_group == 'months' else '' }>Months</option>
                    <option value="years" ${ 'selected="selected"' if time_group == 'years' else '' }>Years</option>
                </select>
            </label>
        </dd>

        <dd>
            <label>Show as
                <select name="as_percent">
                    <option value="1" ${ 'selected="selected"' if as_percent else '' }>Percent</option>
                    <option value="0" ${ 'selected="selected"' if not as_percent else '' }>Count</option>
                </select>
            </label>
        </dd>

        <dd>
            <label>Cohorts to show
                <select name="num_results">
                    <option value="7" ${ 'selected="selected"' if num_results == 7 else '' }>7</option>
                    <option value="28" ${ 'selected="selected"' if num_results == 28 else '' }>28</option>
                    <option value="31" ${ 'selected="selected"' if num_results == 31 else '' }>31</option>
                    <option value="" disabled="disabled">----</option>
                    <option value="12" ${ 'selected="selected"' if num_results == 12 else '' }>12</option>
                    <option value="24" ${ 'selected="selected"' if num_results == 24 else '' }>24</option>
                    <option value="" disabled="disabled">----</option>
                    <option value="4" ${ 'selected="selected"' if num_results == 4 else '' }>4</option>
                    <option value="52" ${ 'selected="selected"' if num_results == 52 else '' }>52</option>
                    <option value="104" ${ 'selected="selected"' if num_results == 104 else '' }>104</option>
                </select>
            </label>
        </dd>

        <dd>
            <label>Follow-up periods
                <select name="num_of_rows">
                    <option value="3" ${ 'selected="selected"' if num_of_rows == 3 else '' }>3</option>
                    <option value="6" ${ 'selected="selected"' if num_of_rows == 6 else '' }>6</option>
                    <option value="12" ${ 'selected="selected"' if num_of_rows == 12 else '' }>12</option>
                    <option value="24" ${ 'selected="selected"' if num_of_rows == 24 else '' }>24</option>
                    <option value="48" ${ 'selected="selected"' if num_of_rows == 48 else '' }>48</option>
                </select>
            </label>
        </dd>

        <dd>
            <label>Start date
                <input name="start_date" type="date" value="${ start_date if start_date else "" | h }" />
            </label>
        </dd>

        <dd>
            <input type="submit" value="Show me results" />
        </dd>
    </dl>
</form>

<%doc>
    The library is inlined here, after the form markup, so the browser can
    render the form before parsing/executing ~50KB of JS.
</%doc>
%if include_assets:
<script>${ tom_select_js | n }</script>
%endif

<script>
(function () {
    // Turn the event dropdowns into searchable selects. With hundreds of
    // bitmapist events, scrolling a native <select> is painful; Tom Select
    // adds a type-to-filter search box while still submitting the same value.
    function ready() {
        document.querySelectorAll('.cohort_form.cohort_pending').forEach(function (form) {
            form.classList.remove('cohort_pending');
        });
    }
    if (typeof TomSelect === 'undefined') {
        // Library failed to load for some reason; leave the native <select>s
        // in place rather than throwing.
        console.warn('Tom Select unavailable; cohort event dropdowns not enhanced.');
        ready();
        return;
    }
    // A select Tom Select can't take over must still be usable natively.
    try {
        document.querySelectorAll('.cohort_form select.cohort-event-select').forEach(function (el) {
            // The form fragment may be rendered more than once on a page, so
            // this initializer can run again over selects that are already
            // enhanced. Tom Select throws if re-initialized, so skip those.
            // (Only <select>s: Tom Select copies their class onto its wrapper.)
            if (el.tomselect) {
                return;
            }
            new TomSelect(el, {
                maxOptions: null,           // never truncate the filtered list
                maxItems: null,             // AND as many events as needed
                hideSelected: true,
                closeAfterSelect: true,
                lockOptgroupOrder: true,    // groups stay in the caller's order while searching
                searchField: ['text', 'value', 'group'],
                // Rank events by their own label and key first. A section name
                // only matches from the start of one of its words ("bill" finds
                // Billing; "ai" doesn't find everything in "Lifecycle emails"),
                // and those events rank below direct matches.
                score: function (query) {
                    var direct = this.sifter.getScoreFunction(
                        query, Object.assign(this.getSearchOptions(), {fields: ['text', 'value']}));
                    var words = query.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean);
                    return function (item) {
                        var score = direct(item);
                        if (score || !words.length) {
                            return score;
                        }
                        var own = ((item.text || '') + ' ' + (item.value || '')).toLowerCase();
                        var section = (item.group || '').toLowerCase().split(/[^\p{L}\p{N}]+/u);
                        return words.every(function (word) {
                            return own.indexOf(word) !== -1 || section.some(function (part) {
                                return part.indexOf(word) === 0;
                            });
                        }) ? 0.001 : 0;
                    };
                },
                // A host's own Tom Select build may not include this plugin.
                plugins: TomSelect.plugins && TomSelect.plugins.remove_button
                    ? {remove_button: {title: 'Remove'}}
                    : {},
                render: {
                    option: function (data, escape) {
                        return '<div class="cohort_option"><span>' + escape(data.text) +
                            '</span><code>' + escape(data.value) + '</code></div>';
                    },
                    item: function (data, escape) {
                        return '<div title="' + escape(data.value) + '">' + escape(data.text) + '</div>';
                    },
                    optgroup_header: function (data, escape) {
                        if (!data.label) {
                            return '<div class="optgroup-header cohort_divider"></div>';
                        }
                        return '<div class="optgroup-header">' + escape(data.label) + '</div>';
                    }
                }
            });
        });
    } finally {
        ready();
    }
})();
</script>

<%def name="render_options(select_name, groups, selected, form_id)">
    <select name="${ select_name }" id="${ form_id }-${ select_name }" class="cohort-event-select" multiple="multiple" required="required" data-placeholder="Add an event&hellip;">
        %for title, section, options in groups:
            %if title is None:
                ${ render_option_tags(options, selected, section) }
            %else:
                <optgroup label="${ title | h }">
                    ${ render_option_tags(options, selected, section) }
                </optgroup>
            %endif
        %endfor
    </select>
</%def>

<%def name="render_option_tags(options, selected, group)">
    %for label, value in options:
        <option value="${ value | h }" data-group="${ group | h }" ${ 'selected="selected"' if value in selected else '' }>${ label | h }</option>
    %endfor
</%def>
