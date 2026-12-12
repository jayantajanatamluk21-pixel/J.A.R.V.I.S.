import sys
import types
import os

# Register 'Backend' package in sys.modules pointing to 'core/'
# so that any legacy import like 'import Backend.Memory' or 'from Backend.TaskManager import ...'
# resolves directly to the core modules without modification.
_core_dir = os.path.dirname(os.path.abspath(__file__))
if "Backend" not in sys.modules:
    _backend_pkg = types.ModuleType("Backend")
    _backend_pkg.__path__ = [_core_dir]
    _backend_pkg.__file__ = os.path.join(_core_dir, "__init__.py")
    sys.modules["Backend"] = _backend_pkg
