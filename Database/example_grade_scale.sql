-- OPTIONAL example 10-point grade scale for demonstration only; confirm institutional rules first.
SET DEFINE OFF
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
WHENEVER OSERROR EXIT FAILURE ROLLBACK
DECLARE n NUMBER;
BEGIN
 IF USER <> 'EDUSPHERE_OWNER' OR SYS_CONTEXT('USERENV','CON_NAME') <> 'XEPDB1' THEN RAISE_APPLICATION_ERROR(-20990,'Wrong owner or PDB'); END IF;
 SELECT COUNT(*) INTO n FROM GRADE_SCALE;
 IF n<>0 THEN RAISE_APPLICATION_ERROR(-20995,'Existing grade scale; stop'); END IF;
END;
/
INSERT INTO GRADE_SCALE(Grade_Code,Min_Percentage,Max_Percentage,Grade_Point) VALUES ('A',90,100,10);
INSERT INTO GRADE_SCALE(Grade_Code,Min_Percentage,Max_Percentage,Grade_Point) VALUES ('B',80,89.99,8);
INSERT INTO GRADE_SCALE(Grade_Code,Min_Percentage,Max_Percentage,Grade_Point) VALUES ('C',70,79.99,7);
INSERT INTO GRADE_SCALE(Grade_Code,Min_Percentage,Max_Percentage,Grade_Point) VALUES ('D',50,69.99,5);
INSERT INTO GRADE_SCALE(Grade_Code,Min_Percentage,Max_Percentage,Grade_Point) VALUES ('F',0,49.99,0);
COMMIT;
PROMPT PASS: EXAMPLE_GRADE_SCALE_CREATED
EXIT SUCCESS
