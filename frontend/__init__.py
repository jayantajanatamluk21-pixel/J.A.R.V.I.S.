import sys

# Register 'Frontend' in sys.modules so both 'from frontend.GUI' and 'from Frontend.GUI' resolve
from . import GUI
sys.modules['Frontend'] = sys.modules[__name__]
sys.modules['Frontend.GUI'] = GUI
