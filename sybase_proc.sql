-- =========================================
-- Procedure: sp_log_access
-- =========================================
CREATE PROCEDURE sp_log_access
    @user_id INT,
    @timestamp DATETIME
AS
BEGIN
    INSERT INTO audit_log (user_id, access_time)
    VALUES (@user_id, @timestamp)
END
GO

-- =========================================
-- Procedure: sp_fetch_metadata
-- =========================================
CREATE PROCEDURE sp_fetch_metadata
    @table_name VARCHAR(255)
AS
BEGIN
    SELECT * FROM metadata WHERE table_name = @table_name
    EXEC sp_log_access 123, GETDATE
END
GO

-- =========================================
-- Procedure: sp_aggregate_sales
-- =========================================
CREATE PROCEDURE sp_aggregate_sales
    @region VARCHAR(100)
AS
BEGIN
    SELECT region_id FROM regions WHERE name = @region

    SELECT SUM(amount) AS total_amount FROM sales
    WHERE region_id IN (
        SELECT id FROM regions WHERE name = @region
    )
END
GO

-- =========================================
-- Procedure: sp_main_report
-- =========================================
CREATE PROCEDURE sp_main_report
    @report_id INT
AS
BEGIN
    DECLARE @region VARCHAR(100)

    SELECT TOP 1 @region = name FROM regions

    EXEC sp_aggregate_sales @region

    SELECT * FROM report WHERE report_id = @report_id

    EXEC sp_fetch_metadata 'sales'
END
GO

-- =========================================
-- Procedure: sp_get_address
-- =========================================
CREATE PROCEDURE sp_get_address
    @addr_id INT
AS
BEGIN
    SELECT * FROM address WHERE addr_id = @addr_id
END
GO

-- =========================================
-- Procedure: sp_get_customer
-- =========================================
CREATE PROCEDURE sp_get_customer
    @cust_id INT
AS
BEGIN
    SELECT * FROM customer WHERE cust_id = @cust_id

    EXEC sp_get_address 456
END
GO

-- =========================================
-- Procedure: sp_nested_query
-- =========================================
CREATE PROCEDURE sp_nested_query
    @order_id INT
AS
BEGIN
    SELECT * FROM orders o
    WHERE o.order_id = @order_id
    AND EXISTS (
        SELECT 1 FROM order_items oi
        JOIN products p ON oi.product_id = p.id
        WHERE oi.order_id = o.order_id
    )
END
GO

-- =========================================
-- Procedure: sp_update_inventory
-- =========================================
CREATE PROCEDURE sp_update_inventory
AS
BEGIN
    DECLARE @product_id INT
    DECLARE @quantity INT

    DECLARE inventory_cursor CURSOR FOR
        SELECT product_id FROM products WHERE discontinued = 0

    OPEN inventory_cursor

    FETCH inventory_cursor INTO @product_id
    WHILE @@sqlstatus = 0
    BEGIN
        SELECT @quantity = SUM(quantity)
        FROM inventory
        WHERE product_id = @product_id

        IF @quantity < 10
        BEGIN
            UPDATE products
            SET restock = 1
            WHERE product_id = @product_id
        END

        FETCH inventory_cursor INTO @product_id
    END

    CLOSE inventory_cursor
    DEALLOCATE inventory_cursor
END
GO
