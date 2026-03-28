from os import path

from setuptools import find_packages, setup

this_directory = path.abspath(path.dirname(__file__))
with open(path.join(this_directory, "README.md"), encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="robocasa_runtime",
    packages=[package for package in find_packages() if package.startswith("robocasa_runtime")],
    include_package_data=True,
    python_requires=">=3.10",
    description="Standalone runtime HTTP API package for RoboCasa environments",
    version="0.1.0",
    long_description=long_description,
    long_description_content_type="text/markdown",
)
