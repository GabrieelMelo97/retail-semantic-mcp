{% macro read_raw_table(table_name) -%}
    {%- if target.type == 'duckdb' -%}
        read_parquet('{{ var("raw_data_dir") }}/{{ table_name }}.parquet')
    {%- else -%}
        {{ source('raw_retail', table_name) }}
    {%- endif -%}
{%- endmacro %}
