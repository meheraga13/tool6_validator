-- sp_log_access
CREATE OR REPLACE PROCEDURE sp_log_access(user_id INT, timestamp TIMESTAMP)
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO audit_log (user_id, access_time)
    VALUES (user_id, timestamp);
END;
$$;

-- sp_fetch_metadata
CREATE OR REPLACE PROCEDURE sp_fetch_metadata(table_name TEXT)
LANGUAGE plpgsql AS $$
BEGIN
    SELECT * FROM metadata WHERE table_name = table_name;
    CALL sp_log_access(123, NOW());
END;
$$;

-- sp_aggregate_sales
CREATE OR REPLACE PROCEDURE sp_aggregate_sales(region TEXT)
LANGUAGE plpgsql AS $$
BEGIN
    SELECT region_id FROM regions WHERE name = region;
    SELECT SUM(amount) AS total_amount FROM sales WHERE region_id IN (
        SELECT id FROM regions WHERE name = region
    );
END;
$$;

-- sp_main_report
CREATE OR REPLACE PROCEDURE sp_main_report(report_id INT)
LANGUAGE plpgsql AS $$
DECLARE
    region TEXT;
BEGIN
    SELECT name INTO region FROM regions LIMIT 1;
    CALL sp_aggregate_sales(region);
    SELECT * FROM report WHERE report_id = report_id;
    CALL sp_fetch_metadata('sales');
END;
$$;

-- sp_get_address
CREATE OR REPLACE PROCEDURE sp_get_address(addr_id INT)
LANGUAGE plpgsql AS $$
BEGIN
    SELECT * FROM address WHERE addr_id = addr_id;
END;
$$;

-- sp_get_customer
CREATE OR REPLACE PROCEDURE sp_get_customer(cust_id INT)
LANGUAGE plpgsql AS $$
BEGIN
    SELECT * FROM customer WHERE cust_id = cust_id;
    CALL sp_get_address(456);
END;
$$;

-- sp_nested_query
CREATE OR REPLACE PROCEDURE sp_nested_query(order_id INT)
LANGUAGE plpgsql AS $$
BEGIN
    SELECT * FROM orders o
    WHERE o.order_id = order_id
    AND EXISTS (
        SELECT 1 FROM order_items oi
        JOIN products p ON oi.product_id = p.id
        WHERE oi.order_id = o.order_id
    );
END;
$$;

-- sp_update_inventory
CREATE OR REPLACE PROCEDURE sp_update_inventory()
LANGUAGE plpgsql AS $$
DECLARE
    product_id INT;
    quantity INT;
    inventory_cursor CURSOR FOR
        SELECT product_id FROM products WHERE discontinued = FALSE;
BEGIN
    OPEN inventory_cursor;
    LOOP
        FETCH inventory_cursor INTO product_id;
        EXIT WHEN NOT FOUND;

        SELECT SUM(quantity) INTO quantity FROM inventory WHERE product_id = product_id;
        IF quantity < 10 THEN
            UPDATE products SET restock = TRUE WHERE product_id = product_id;
        END IF;
    END LOOP;

    CLOSE inventory_cursor;
END;
$$;
