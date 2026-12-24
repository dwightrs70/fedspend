{# Shared key expressions, so facts and dimensions can never disagree on how a key is built. #}

{% macro recipient_id(uei, name) %}
    coalesce({{ uei }}, case when {{ name }} is not null then 'name:' || upper(trim({{ name }})) end)
{% endmacro %}

{% macro agency_key(code, sub_agency_name) %}
    md5(coalesce({{ code }}, '') || '|' || coalesce({{ sub_agency_name }}, ''))
{% endmacro %}
