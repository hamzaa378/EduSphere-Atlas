import unittest
from decimal import Decimal
from accounts.oracle_identity import oracle_identity
class IdentityTests(unittest.TestCase):
    def test_driver_numbers(self):
        for n in (5,5.,Decimal('5.00')):self.assertIs(type(oracle_identity(n)),int);self.assertEqual(oracle_identity(n),5)
    def test_optional(self):self.assertIsNone(oracle_identity(None))
    def test_invalid(self):
        for n in (True,'5',0,-1,1.5,Decimal('1.5'),float('nan'),float('inf'),Decimal('NaN'),2147483648):
            with self.assertRaises(ValueError):oracle_identity(n)
