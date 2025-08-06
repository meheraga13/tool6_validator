CREATE OR REPLACE FUNCTION acmeerp.usp_process_full_payroll_cycle(
    payperiodstart DATE,
    payperiodend   DATE
)
RETURNS VOID AS $$
DECLARE
    employeeid     INT;
    basesalary     NUMERIC(18,2);
    bonus          NUMERIC(18,2);
    grosssalary    NUMERIC(18,2);
    tax            NUMERIC(18,2);
    netsalary      NUMERIC(18,2);
    currency       CHAR(3);
    convertedsalary NUMERIC(18,2);
    exchangerate   NUMERIC(18,6);
    currentdate    TIMESTAMP := NOW();
BEGIN
    -- Create temp table for payroll calculations
    DROP TABLE IF EXISTS temp_payroll_calc;
    CREATE TEMP TABLE temp_payroll_calc (
        employeeid     INT,
        basesalary     NUMERIC(18,2),
        bonus          NUMERIC(18,2),
        grosssalary    NUMERIC(18,2),
        tax            NUMERIC(18,2),
        netsalary      NUMERIC(18,2),
        currency       CHAR(3),
        convertedsalary NUMERIC(18,2)
    ) ON COMMIT DROP;

    -- Initial load from employees with salary logic
    INSERT INTO temp_payroll_calc(employeeid, basesalary, bonus, grosssalary, tax, netsalary, currency)
    SELECT
        e.employeeid,
        e.basesalary,
        CASE
            WHEN DATE_PART('year', AGE(payperiodend, e.hiredate)) >= 10 THEN e.basesalary * 0.15
            WHEN DATE_PART('year', AGE(payperiodend, e.hiredate)) >= 5 THEN e.basesalary * 0.10
            WHEN DATE_PART('year', AGE(payperiodend, e.hiredate)) >= 2 THEN e.basesalary * 0.05
            ELSE 0
        END AS bonus,
        e.basesalary +
        CASE
            WHEN DATE_PART('year', AGE(payperiodend, e.hiredate)) >= 10 THEN e.basesalary * 0.15
            WHEN DATE_PART('year', AGE(payperiodend, e.hiredate)) >= 5 THEN e.basesalary * 0.10
            WHEN DATE_PART('year', AGE(payperiodend, e.hiredate)) >= 2 THEN e.basesalary * 0.05
            ELSE 0
        END AS grosssalary,
        CASE
            WHEN e.basesalary <= 50000 THEN e.basesalary * 0.1
            WHEN e.basesalary <= 75000 THEN e.basesalary * 0.15
            ELSE e.basesalary * 0.2
        END AS tax,
        (e.basesalary +
        CASE
            WHEN DATE_PART('year', AGE(payperiodend, e.hiredate)) >= 10 THEN e.basesalary * 0.15
            WHEN DATE_PART('year', AGE(payperiodend, e.hiredate)) >= 5 THEN e.basesalary * 0.10
            WHEN DATE_PART('year', AGE(payperiodend, e.hiredate)) >= 2 THEN e.basesalary * 0.05
            ELSE 0
        END) -
        CASE
            WHEN e.basesalary <= 50000 THEN e.basesalary * 0.1
            WHEN e.basesalary <= 75000 THEN e.basesalary * 0.15
            ELSE e.basesalary * 0.2
        END AS netsalary,
        COALESCE(e.currency, 'USD') AS currency
    FROM acmeerp.employees e;

    -- Cursor processing for currency conversion
    FOR employeeid, grosssalary, currency IN
        SELECT employeeid, grosssalary, currency FROM temp_payroll_calc
    LOOP
        IF currency <> 'USD' THEN
            SELECT ratetobase
            INTO exchangerate
            FROM acmeerp.exchangerates
            WHERE currencycode = currency AND ratedate <= currentdate::DATE
            ORDER BY ratedate DESC
            LIMIT 1;

            IF exchangerate IS NULL THEN
                exchangerate := 1;
            END IF;

            convertedsalary := grosssalary * exchangerate;
        ELSE
            convertedsalary := grosssalary;
        END IF;

        UPDATE temp_payroll_calc
        SET convertedsalary = convertedsalary
        WHERE employeeid = employeeid;
    END LOOP;

    -- Bulk insert into PayrollLogs
    INSERT INTO acmeerp.payrolllogs(employeeid, payperiodstart, payperiodend, grosssalary, taxdeducted)
    SELECT employeeid, payperiodstart, payperiodend, convertedsalary, tax
    FROM temp_payroll_calc;

EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'Error occurred in payroll cycle: %', SQLERRM;
    RAISE;
END;
$$ LANGUAGE plpgsql;
