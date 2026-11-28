"""Convert trusted driver NUMBER identities without silently truncating values."""
from decimal import Decimal
from math import isfinite

def oracle_identity(value):
    if value is None:return None
    if (isinstance(value,bool) or not isinstance(value,(int,float,Decimal)) or
        (isinstance(value,float) and not isfinite(value)) or
        (isinstance(value,Decimal) and not value.is_finite()) or
        not 0<value<=2147483647 or int(value)!=value):
        raise ValueError('Invalid database identity.')
    return int(value)
