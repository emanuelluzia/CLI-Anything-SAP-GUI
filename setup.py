from pathlib import Path

from setuptools import find_namespace_packages, setup

setup(
    name="cli-anything-sap-gui",
    version="0.3.1",
    description="Read-only CLI for existing SAP GUI for Windows sessions",
    long_description=Path(__file__).with_name("README.md").read_text(encoding="utf-8"),
    long_description_content_type="text/markdown",
    license_expression="Apache-2.0",
    license_files=["LICENSE", "NOTICE"],
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Operating System :: Microsoft :: Windows",
        "Programming Language :: Python :: 3 :: Only",
        "Environment :: Console",
    ],
    python_requires=">=3.11",
    packages=find_namespace_packages(
        include=["cli_anything.sap_gui", "cli_anything.sap_gui.core",
                 "cli_anything.sap_gui.utils", "cli_anything.sap_gui.skills"]
    ),
    include_package_data=False,
    package_data={"cli_anything.sap_gui": [
        "skills/SKILL.md", "utils/LICENSE-CLI-Anything.txt", "README.md",
    ]},
    install_requires=["click>=8.1,<9", "pywin32>=306; sys_platform == 'win32'"],
    extras_require={"test": ["pytest>=8,<10"]},
    entry_points={"console_scripts": [
        "cli-anything-sap-gui=cli_anything.sap_gui.sap_gui_cli:main",
    ]},
)
