"""Wheels carry a native library, so they are platform-specific, but not tied to
a Python version (the library is loaded with ctypes): tags are py3-none-<platform>.
YUKE_PLAT_NAME overrides the platform tag, e.g. manylinux_2_28_x86_64."""

import os

from setuptools import setup
from setuptools.dist import Distribution

try:
    from setuptools.command.bdist_wheel import bdist_wheel
except ImportError:
    from wheel.bdist_wheel import bdist_wheel


class BinaryDistribution(Distribution):
    def has_ext_modules(self):
        return True


class PlatformWheel(bdist_wheel):
    def finalize_options(self):
        super().finalize_options()
        self.root_is_pure = False

    def get_tag(self):
        _, _, Plat = super().get_tag()
        return "py3", "none", os.environ.get("YUKE_PLAT_NAME") or Plat


setup(distclass=BinaryDistribution, cmdclass={"bdist_wheel": PlatformWheel})
