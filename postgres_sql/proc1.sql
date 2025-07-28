CREATE FUNCTION sp_main_report(report_id INT)
RETURNS void AS $$
DECLARE
    region VARCHAR(50);
BEGIN
    PERFORM sp_aggregate_sales(region);
    SELECT * FROM report WHERE report_id = report_id;
    PERFORM sp_fetch_metadata('sales');
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION sp_aggregate_sales(region VARCHAR)
RETURNS NUMERIC AS $$
DECLARE
    region_id INT;
    total NUMERIC;
BEGIN
    SELECT id INTO region_id FROM regions WHERE name = region;

    SELECT SUM(amount) INTO total
    FROM sales
    WHERE region_id = region_id;

    RETURN total;
END;
$$ LANGUAGE plpgsql;

