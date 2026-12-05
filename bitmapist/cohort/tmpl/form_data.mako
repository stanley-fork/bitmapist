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

/* Only the fields of the chosen mode show. The others still submit, so their
   events survive a run. */
.cohort_form[data-mode="cohort"] [data-for-mode="funnel"],
.cohort_form[data-mode="funnel"] [data-for-mode="cohort"] {
    display: none;
}

.cohort_form .cohort_modes {
    display: inline-flex;
    margin: 0 0 16px;
    padding: 2px;
    border-radius: 8px;
    background: rgba(0, 0, 0, 0.05);
}

.cohort_form .cohort_modes label {
    position: relative;
    padding: 4px 14px;
    border-radius: 6px;
    color: #666;
    font-weight: 600;
    cursor: pointer;
}

.cohort_form .cohort_modes input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
}

.cohort_form .cohort_modes label:has(input:checked) {
    background: #fff;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.12);
    color: #202020;
}

.cohort_form .cohort_modes label:has(input:focus-visible) {
    outline: 2px solid #666;
    outline-offset: 2px;
}

.cohort_form .cohort_funnel_input {
    margin: 0 0 16px;
    padding: 0;
    border: 0;
}

.cohort_form .cohort_funnel_input legend {
    padding: 0;
    margin-bottom: 4px;
    font-weight: 600;
}

.cohort_form .cohort_funnel_hint {
    margin: 0 0 10px;
    font-size: 12px;
    color: #666;
}

.cohort_form .cohort_steps {
    margin: 0 0 8px;
    padding: 0;
    list-style: none;
}

.cohort_form .cohort_step {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 8px;
}

.cohort_form .cohort_step_tools {
    display: flex;
    gap: 4px;
}

.cohort_form .cohort_step_tools button,
.cohort_form .cohort_add_step {
    height: 32px;
    border: 1px solid #d3d3d3;
    border-radius: 6px;
    background: #fff;
    color: #202020;
    font: inherit;
    cursor: pointer;
}

.cohort_form .cohort_step_tools button {
    width: 32px;
    padding: 0;
}

.cohort_form .cohort_add_step {
    margin-left: 172px;
    padding: 0 12px;
}

.cohort_form .cohort_step_tools button:hover:not(:disabled),
.cohort_form .cohort_add_step:hover:not(:disabled) {
    background: #f2efed;
}

.cohort_form .cohort_step_tools button:disabled,
.cohort_form .cohort_add_step:disabled {
    opacity: 0.4;
    cursor: default;
}

/* A step is one event: without JS, a plain dropdown rather than a list box. */
.cohort_form select.cohort-event-select.cohort-step-select {
    height: 36px;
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

<form action="${ action_url | h }" method="GET" class="cohort_form" data-mode="${ mode }" autocomplete="off">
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
    %if funnel_enabled:
    <%doc>
        Switching only works with the script, which shows the chosen mode's
        fields. Until it runs, the radios are inert and this field submits the
        mode the page was rendered in.
    </%doc>
    <input type="hidden" name="mode" value="${ mode }" class="cohort_mode_fallback" />
    <div class="cohort_modes" role="radiogroup" aria-label="Analysis">
        <label><input type="radio" value="cohort" disabled="disabled" ${ 'checked="checked"' if mode == 'cohort' else '' } />Cohort</label>
        <label><input type="radio" value="funnel" disabled="disabled" ${ 'checked="checked"' if mode == 'funnel' else '' } />Funnel</label>
    </div>
    %endif

    <%doc>
        Both modes' fields submit, so switching back after a run finds the other
        mode's events still there; only the shown mode's are required.
    </%doc>
    <dl class="cohort_query" data-for-mode="cohort">
        <dd>
            <label class="cohort_lead" for="${ form_id }-select1">Show me people who</label>
            ${ render_options('select1', selections1, selected1, form_id, mode == 'cohort') }
        </dd>
        <dd>
            <label class="cohort_lead" for="${ form_id }-select2">and then came back to</label>
            ${ render_options('select2', selections2, selected2, form_id, mode == 'cohort') }
        </dd>
    </dl>

    %if funnel_enabled:
    <fieldset class="cohort_funnel_input" data-for-mode="funnel" data-min-steps="${ funnel_min_steps }" data-max-steps="${ funnel_max_steps }" data-step-id="${ form_id }-step-">
        <legend>Funnel steps</legend>
        <p class="cohort_funnel_hint">People enter with step 1. Each later step also counts them only if they did it in the window, in any order.</p>
        <% known = {value for _title, _section, options in funnel_groups for _label, value in options} %>
        <ol class="cohort_steps">
            %for k, step in enumerate(funnel_steps):
            ${ render_step(k, step, funnel_groups, known, form_id, mode == 'funnel') }
            %endfor
        </ol>
        <button type="button" class="cohort_add_step" disabled="disabled">+ Add step</button>
        <template class="cohort_step_template">${ render_step(None, '', funnel_groups, known, form_id, True) }</template>
    </fieldset>
    %endif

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

        <dd data-for-mode="cohort">
            <label>Show as
                <select name="as_percent">
                    <option value="1" ${ 'selected="selected"' if as_percent else '' }>Percent</option>
                    <option value="0" ${ 'selected="selected"' if not as_percent else '' }>Count</option>
                </select>
            </label>
        </dd>

        <dd>
            <label>
                %if funnel_enabled:
                <span data-for-mode="cohort">Cohorts to show</span><span data-for-mode="funnel">Entry periods</span>
                %else:
                Cohorts to show
                %endif
                <select name="num_results">
                    <% presets = (7, 28, 31, None, 12, 24, None, 4, 52, 104) %>
                    %for value in presets:
                    %if value is None:
                    <option value="" disabled="disabled">----</option>
                    %else:
                    <option value="${ value }" ${ 'selected="selected"' if num_results == value else '' }>${ value }</option>
                    %endif
                    %endfor
                    %if num_results not in presets:
                    <option value="${ num_results }" selected="selected">${ num_results }</option>
                    %endif
                </select>
            </label>
        </dd>

        <dd data-for-mode="cohort">
            <label>Follow-up periods
                <select name="num_of_rows">
                    %for value in sorted({3, 6, 12, 24, 48, num_of_rows}):
                    <option value="${ value }" ${ 'selected="selected"' if num_of_rows == value else '' }>${ value }</option>
                    %endfor
                </select>
            </label>
        </dd>

        %if funnel_enabled:
        <dd data-for-mode="funnel">
            <label>Window
                <select name="funnel_window" class="cohort_window">
                    %for value, text in funnel_window_options:
                    <option value="${ value }" ${ 'selected="selected"' if funnel_window == value else '' }>${ text }</option>
                    %endfor
                </select>
            </label>
        </dd>
        %endif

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

    function each(nodes, fn) {
        Array.prototype.forEach.call(nodes, fn);
    }

    // Rank events by their own label and key first. A section name only
    // matches from the start of one of its words ("bill" finds Billing; "ai"
    // doesn't find everything in "Lifecycle emails"), and those events rank
    // below direct matches.
    function score(query) {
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
    }

    var render = {
        option: function (data, escape) {
            // An event another funnel step already uses says which step.
            var note = data.usedIn ? 'Used in step ' + data.usedIn : data.value;
            return '<div class="cohort_option"><span>' + escape(data.text) +
                '</span><code>' + escape(String(note)) + '</code></div>';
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
    };

    function enhance(el) {
        // The form fragment may be rendered more than once on a page, so this
        // can run again over selects that are already enhanced. Tom Select
        // throws if re-initialized, so skip those. (Only <select>s: Tom Select
        // copies their class onto its wrapper.)
        if (typeof TomSelect === 'undefined' || el.tomselect) {
            return;
        }
        var options = {
            maxOptions: null,           // never truncate the filtered list
            closeAfterSelect: true,
            lockOptgroupOrder: true,    // groups stay in the caller's order while searching
            searchField: ['text', 'value', 'group'],
            score: score,
            render: render
        };
        if (el.multiple) {
            options.maxItems = null;    // AND as many events as needed
            options.hideSelected = true;
            // A host's own Tom Select build may not include this plugin.
            options.plugins = TomSelect.plugins && TomSelect.plugins.remove_button
                ? {remove_button: {title: 'Remove'}}
                : {};
        } else {
            options.maxItems = 1;       // a funnel step is one event
        }
        // One picker that fails stays a native <select>; the rest still work.
        try {
            new TomSelect(el, options);
        } catch (error) {
            console.warn('Cohort event picker not enhanced:', error);
            // The constructor sets el.tomselect before it can fail; drop the
            // half-built instance so the rest of the script uses the <select>.
            if (el.tomselect) {
                try {
                    el.tomselect.destroy();
                } catch (ignored) {
                    // Too broken to tear down; forgetting it is enough.
                }
                delete el.tomselect;
            }
        }
    }

    function picked(select) {
        return Array.prototype.filter.call(select.options, function (option) {
            return option.selected && option.value;
        }).map(function (option) {
            return option.value;
        });
    }

    // Whether `select` can take `value`: a submitted event the host no longer
    // offers stays in its own row, but nothing should copy it elsewhere.
    function offers(select, value) {
        return Array.prototype.some.call(select.options, function (option) {
            return option.value === value && !option.disabled
                && !option.hasAttribute('data-unavailable');
        });
    }

    function pick(select, values) {
        if (select.tomselect) {
            select.tomselect.setValue(select.multiple ? values : values[0], true);
            return;
        }
        each(select.options, function (option) {
            option.selected = values.indexOf(option.value) !== -1;
        });
    }

    // A funnel step can't repeat another's event: grey out each event the
    // other steps use, and say which step has it.
    function markUsed(list) {
        var selects = Array.prototype.slice.call(list.querySelectorAll('select[name="funnel"]'));
        var usedIn = Object.create(null);  // event names may be "constructor"
        selects.forEach(function (select, i) {
            if (select.value && !usedIn[select.value]) {
                usedIn[select.value] = i + 1;
            }
        });
        selects.forEach(function (select, i) {
            var ts = select.tomselect;
            each(select.options, function (option) {
                if (!option.value) {
                    return;
                }
                var step = usedIn[option.value];
                var used = Boolean(step) && step !== i + 1 && option.value !== select.value;
                option.disabled = used;
                var data = ts && ts.options[option.value];
                if (data && (Boolean(data.disabled) !== used || data.usedIn !== (used ? step : undefined))) {
                    var next = Object.assign({}, data, {disabled: used, usedIn: used ? step : undefined});
                    // The cached node would come back unchanged if the option
                    // isn't in the open dropdown right now.
                    delete next.$div;
                    ts.updateOption(option.value, next);
                }
            });
        });
    }

    // Fill the mode being switched to from the other one, but only when it's
    // empty, and only with what carries over exactly: a funnel step is one
    // event, so a cohort side with several ANDed events isn't copied.
    function carryOver(form, mode) {
        var side1 = form.querySelector('select[name="select1"]');
        var side2 = form.querySelector('select[name="select2"]');
        var list = form.querySelector('.cohort_steps');
        if (!side1 || !side2 || !list) {
            return;
        }
        var steps = Array.prototype.slice.call(list.querySelectorAll('select[name="funnel"]'));
        var chosen = steps.map(function (step) {
            return step.value;
        });
        var first = picked(side1);
        var second = picked(side2);
        // Hosts can offer different events to each mode: copy only when every
        // event has somewhere to go, or the copy would be partial.
        if (mode === 'funnel' && !chosen.some(Boolean)) {
            // Step 1 is where people enter: without it, copy nothing.
            var goal1 = second.length === 1 && second[0] !== first[0] ? second[0] : null;
            if (first.length !== 1 || !offers(steps[0], first[0])
                    || (goal1 && !offers(steps[1], goal1))) {
                return;
            }
            pick(steps[0], first);
            if (goal1) {
                pick(steps[1], [goal1]);
            }
            markUsed(list);
        } else if (mode === 'cohort' && !first.length && !second.length) {
            // Who did step 1, and when they came back to the funnel's goal:
            // the first and last rows themselves, not the nearest filled ones.
            var entry = chosen[0];
            var goal = chosen[chosen.length - 1];
            if (entry && goal && chosen.length > 1 && offers(side1, entry) && offers(side2, goal)) {
                pick(side1, [entry]);
                pick(side2, [goal]);
            }
        }
    }

    // Show only the chosen mode's fields, and require only theirs. Both
    // modes' fields submit, so each keeps its events across runs.
    function setMode(form, mode, switched, showResults) {
        if (switched) {
            carryOver(form, mode);
        }
        form.setAttribute('data-mode', mode);
        each(form.querySelectorAll('[data-for-mode]'), function (section) {
            var on = section.getAttribute('data-for-mode') === mode;
            each(section.querySelectorAll('select.cohort-event-select'), function (el) {
                el.required = on;
                if (el.tomselect) {
                    el.tomselect.isRequired = on;
                    el.tomselect.refreshState();
                }
            });
        });
        // Results on the page answer the query that ran; another mode's would
        // sit under a form that doesn't match them. On load they already
        // match, and with several forms on a page which results go with which
        // isn't known, so only a switch or reset on a page's one form hides any.
        if ((switched || showResults) && document.querySelectorAll('.cohort_form').length === 1) {
            each(document.querySelectorAll('[data-cohort-results]'), function (results) {
                results.style.display = results.getAttribute('data-cohort-results') === mode ? '' : 'none';
            });
        }
    }

    var UNITS = {days: ['day', 'days'], weeks: ['week', 'weeks'], months: ['month', 'months'], years: ['year', 'years']};

    function relabelWindow(select, timeGroup) {
        var unit = UNITS[timeGroup] || UNITS.days;
        each(select.options, function (option) {
            var n = Number(option.value);
            option.textContent = n === 0 ? 'Entry ' + unit[0] + ' only' : '+' + n + ' ' + unit[n === 1 ? 0 : 1];
        });
    }

    // Bring the shown mode, pickers and step marks in line with the controls,
    // e.g. after a reset or a page restored from the back/forward cache.
    function sync(form, restored) {
        var checked = form.querySelector('.cohort_modes input:checked');
        if (checked) {
            setMode(form, checked.value, false, restored);
        }
        var timeGroup = form.querySelector('select[name="time_group"]');
        var windowSelect = form.querySelector('select.cohort_window');
        if (timeGroup && windowSelect) {
            relabelWindow(windowSelect, timeGroup.value);
        }
        if (restored) {
            each(form.querySelectorAll('select.cohort-event-select'), function (el) {
                if (el.tomselect) {
                    el.tomselect.sync();
                }
            });
        }
        var list = form.querySelector('.cohort_steps');
        if (list) {
            markUsed(list);
        }
    }

    function setupSteps(fieldset) {
        var list = fieldset.querySelector('.cohort_steps');
        var add = fieldset.querySelector('.cohort_add_step');
        var template = fieldset.querySelector('.cohort_step_template');
        var min = Number(fieldset.getAttribute('data-min-steps'));
        var max = Number(fieldset.getAttribute('data-max-steps'));
        var made = list.children.length;

        function renumber() {
            var items = Array.prototype.slice.call(list.children);
            items.forEach(function (item, i) {
                var n = i + 1;
                var buttons = item.querySelectorAll('button[data-step]');
                item.querySelector('label').textContent = 'Step ' + n + (i ? '' : ' (entry)');
                buttons[0].disabled = i === 0;
                buttons[0].setAttribute('aria-label', 'Move step ' + n + ' up');
                buttons[1].disabled = i === items.length - 1;
                buttons[1].setAttribute('aria-label', 'Move step ' + n + ' down');
                buttons[2].disabled = items.length <= min;
                buttons[2].setAttribute('aria-label', 'Remove step ' + n);
            });
            add.disabled = items.length >= max;
            markUsed(list);
        }

        list.addEventListener('change', function () {
            markUsed(list);
        });

        list.addEventListener('click', function (event) {
            var button = event.target.closest('button[data-step]');
            if (!button || !list.contains(button)) {
                return;
            }
            var item = button.closest('.cohort_step');
            var action = button.getAttribute('data-step');
            if (action === 'up' && item.previousElementSibling) {
                list.insertBefore(item, item.previousElementSibling);
            } else if (action === 'down' && item.nextElementSibling) {
                list.insertBefore(item.nextElementSibling, item);
            } else if (action === 'remove' && list.children.length > min) {
                var select = item.querySelector('select');
                if (select.tomselect) {
                    select.tomselect.destroy();
                }
                item.remove();
            }
            renumber();
            // Moving a step keeps focus on the button, unless it can't move further.
            if (action !== 'remove' && !button.disabled) {
                button.focus();
            }
        });

        add.addEventListener('click', function () {
            if (list.children.length >= max) {
                return;
            }
            var item = template.content.firstElementChild.cloneNode(true);
            var select = item.querySelector('select');
            made += 1;
            select.id = fieldset.getAttribute('data-step-id') + made;
            item.querySelector('label').htmlFor = select.id;
            list.appendChild(item);
            enhance(select);
            renumber();
            if (select.tomselect) {
                select.tomselect.focus();
            } else {
                select.focus();
            }
        });

        renumber();
    }

    function wire(form) {
        form.setAttribute('data-wired', '');
        var radios = form.querySelectorAll('.cohort_modes input[type="radio"]');
        if (radios.length) {
            // The radios take over from the field that submits the page's mode.
            var fallback = form.querySelector('.cohort_mode_fallback');
            if (fallback) {
                fallback.remove();
            }
            each(radios, function (radio) {
                radio.name = 'mode';
                radio.disabled = false;
                radio.addEventListener('change', function () {
                    if (radio.checked) {
                        setMode(form, radio.value, true);
                    }
                });
            });
        }
        var fieldset = form.querySelector('.cohort_funnel_input');
        if (fieldset) {
            setupSteps(fieldset);
        }
        var timeGroup = form.querySelector('select[name="time_group"]');
        var windowSelect = form.querySelector('select.cohort_window');
        if (timeGroup && windowSelect) {
            timeGroup.addEventListener('change', function () {
                relabelWindow(windowSelect, timeGroup.value);
            });
        }
        form.addEventListener('reset', function () {
            // Reset changes the controls after this event.
            setTimeout(function () {
                sync(form, true);
            }, 0);
        });
    }

    // Wire the forms first, so the switch and steps work even if a picker fails.
    var forms = Array.prototype.slice.call(document.querySelectorAll('.cohort_form:not([data-wired])'));
    try {
        forms.forEach(wire);
        each(document.querySelectorAll('.cohort_form select.cohort-event-select'), enhance);
        if (typeof TomSelect === 'undefined') {
            // Library failed to load for some reason; leave the native <select>s
            // in place rather than throwing.
            console.warn('Tom Select unavailable; cohort event dropdowns not enhanced.');
        }
    } finally {
        ready();
    }
    forms.forEach(function (form) {
        sync(form, false);
    });
    // One listener for the page, however many form fragments it has.
    if (!window.cohortFormsPageshow) {
        window.cohortFormsPageshow = true;
        window.addEventListener('pageshow', function (event) {
            if (event.persisted) {
                each(document.querySelectorAll('.cohort_form[data-wired]'), function (form) {
                    sync(form, true);
                });
            }
        });
    }
})();
</script>

<%def name="render_options(select_name, groups, selected, form_id, required=True)">
    <select name="${ select_name }" id="${ form_id }-${ select_name }" class="cohort-event-select" multiple="multiple" ${ 'required="required"' if required else '' } data-placeholder="Add an event&hellip;">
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

<%def name="render_step(index, step, groups, known, form_id, required)">
    <%
        # The template row (index None) is numbered and given an id by the script.
        number = '' if index is None else index + 1
        step_id = '' if index is None else '%s-step-%d' % (form_id, number)
    %>
    <li class="cohort_step">
        <label class="cohort_lead" ${ 'for="%s"' % step_id if step_id else '' | n }>Step ${ number }${ ' (entry)' if index == 0 else '' }</label>
        <select name="funnel" ${ 'id="%s"' % step_id if step_id else '' | n } class="cohort-event-select cohort-step-select" ${ 'required="required"' if required else '' } data-placeholder="Choose an event&hellip;">
            <option value=""></option>
            %if step and step not in known:
            <option value="${ step | h }" selected="selected" data-unavailable="">${ step | h } (not available)</option>
            %endif
            %for title, section, options in groups:
                %if title is None:
                    ${ render_option_tags(options, {step}, section) }
                %else:
                    <optgroup label="${ title | h }">
                        ${ render_option_tags(options, {step}, section) }
                    </optgroup>
                %endif
            %endfor
        </select>
        <span class="cohort_step_tools">
            <%doc>Disabled until the script wires them and enables the moves that apply.</%doc>
            <button type="button" data-step="up" aria-label="Move step ${ number } up" disabled="disabled">&uarr;</button>
            <button type="button" data-step="down" aria-label="Move step ${ number } down" disabled="disabled">&darr;</button>
            <button type="button" data-step="remove" aria-label="Remove step ${ number }" disabled="disabled">&times;</button>
        </span>
    </li>
</%def>

<%def name="render_option_tags(options, selected, group)">
    %for label, value in options:
        <option value="${ value | h }" data-group="${ group | h }" ${ 'selected="selected"' if value in selected else '' }>${ label | h }</option>
    %endfor
</%def>
