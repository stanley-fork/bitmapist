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
.cohort_form dd {
    display: inline-block;
    margin-right: 5px;
}

.cohort_form select {
    max-width: 150px;
}

/* The event selects are enhanced with Tom Select, which renders its own
   searchable control. Give that control a usable width, and let the dropdown
   grow past it so labels and event names fit side by side. */
.cohort_form .ts-wrapper {
    display: inline-block;
    min-width: 200px;
    vertical-align: middle;
}

.cohort_form .ts-dropdown {
    width: max(100%, 440px);
}

.cohort_form .ts-dropdown .optgroup-header {
    font-weight: 600;
    color: #202020;
}

.cohort_form .ts-dropdown .optgroup-header.cohort_divider {
    padding: 0;
    margin: 4px 0;
    border-top: 1px solid #e6e6e6;
}

.cohort_form .cohort_option {
    display: flex;
    justify-content: space-between;
    gap: 16px;
}

.cohort_form .cohort_option code {
    color: #808080;
    font-size: 11px;
    white-space: nowrap;
}
</style>

<form action="${ action_url | h }" method="GET" class="cohort_form">
    <dl>
        <dd>
            Show me people who
            ${ render_options('select1', selections1, select1) }
            AND
            ${ render_options('select1b', selections1b, select1b) }
            and then came back to
            ${ render_options('select2', selections2, select2) }
            AND
            ${ render_options('select2b', selections2b, select2b) }
        </dd>

    </dl>

    <dl>
        <dd>
            Group By:
            <select name="time_group">
                <option value="days" ${ 'selected="selected"' if time_group == 'days' else '' }>Days</option>
                <option value="weeks" ${ 'selected="selected"' if time_group == 'weeks' else '' }>Weeks</option>
                <option value="months" ${ 'selected="selected"' if time_group == 'months' else '' }>Months</option>
                <option value="years" ${ 'selected="selected"' if time_group == 'years' else '' }>Years</option>
            </select>
        </dd>

        <dd>
            As percent:
            <select name="as_percent">
                <option value="1" ${ 'selected="selected"' if as_percent else '' }>Yes</option>
                <option value="0" ${ 'selected="selected"' if not as_percent else '' }>No</option>
            </select>
        </dd>

        <dd>
            Cohorts to show:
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
        </dd>

        <dd>
            Follow-up periods:
            <select name="num_of_rows">
                <option value="3" ${ 'selected="selected"' if num_of_rows == 3 else '' }>3</option>
                <option value="6" ${ 'selected="selected"' if num_of_rows == 6 else '' }>6</option>
                <option value="12" ${ 'selected="selected"' if num_of_rows == 12 else '' }>12</option>
                <option value="24" ${ 'selected="selected"' if num_of_rows == 24 else '' }>24</option>
                <option value="48" ${ 'selected="selected"' if num_of_rows == 48 else '' }>48</option>
            </select>
        </dd>

        <dd>
            Start date:
            <input name="start_date" type="date" value="${ start_date if start_date else "" | h }" />
        </dd>
    </dl>

    <dl>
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
    if (typeof TomSelect === 'undefined') {
        // Library failed to load for some reason; leave the native <select>s
        // in place rather than throwing.
        console.warn('Tom Select unavailable; cohort event dropdowns not enhanced.');
        return;
    }
    document.querySelectorAll('.cohort_form .cohort-event-select').forEach(function (el) {
        // The form fragment may be rendered more than once on a page, so
        // this initializer can run again over selects that are already
        // enhanced. Tom Select throws if re-initialized, so skip those.
        if (el.tomselect) {
            return;
        }
        new TomSelect(el, {
            maxOptions: null,           // never truncate the filtered list
            allowEmptyOption: true,     // keep the "------" (no extra filter) choice pickable
            lockOptgroupOrder: true,    // groups stay in the caller's order while searching
            searchField: ['text', 'value', 'group'],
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
})();
</script>

<%def name="render_options(select_name, groups, current_selection)">
    <select name="${ select_name }" class="cohort-event-select">
        %for title, options in groups:
            %if title is None:
                ${ render_option_tags(options, current_selection, '') }
            %else:
                <optgroup label="${ title | h }">
                    ${ render_option_tags(options, current_selection, title) }
                </optgroup>
            %endif
        %endfor
    </select>
</%def>

<%def name="render_option_tags(options, current_selection, group)">
    %for label, value in options:
        <option value="${ value | h }" data-group="${ group | h }" ${ 'selected="selected"' if value == current_selection else '' }>${ label | h }</option>
    %endfor
</%def>
