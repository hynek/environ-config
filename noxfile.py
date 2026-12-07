from __future__ import annotations

import os

from pathlib import Path

import nox


# First version with parallel support.
nox.needs_version = ">=2026.08.10"
nox.options.default_venv_backend = "uv|virtualenv"
nox.options.reuse_existing_virtualenvs = True
nox.options.error_on_external_run = True


ALL_SUPPORTED = [
    # [[[cog
    # for line in open("pyproject.toml"):
    #     if "Programming Language :: Python :: " in line:
    #         cog.outl(f'"{line.rsplit(" ")[-1][:-3]}",')
    # ]]]
    "3.11",
    "3.12",
    "3.13",
    "3.14",
    "3.15",
    # [[[end]]]
]
OLDEST_PYTHON = ALL_SUPPORTED[0]
RUN_UNDER_COVERAGE = [OLDEST_PYTHON, ALL_SUPPORTED[-1]]
NOT_COVERAGE = [v for v in ALL_SUPPORTED if v not in RUN_UNDER_COVERAGE]

# [[[cog
# import yaml
# with open(".readthedocs.yaml") as f:
#     rtd = yaml.safe_load(f)
# cog.outl(f'DOCS_PYTHON = "{rtd["build"]["tools"]["python"]}"')
# ]]]
DOCS_PYTHON = "3.14"
# [[[end]]]

# [[[cog
# import tomllib
# with open("pyproject.toml", "rb") as f:
#     deps = tomllib.load(f)["project"]["dependencies"]
# for dep in deps:
#     if dep.startswith("attrs"):
#         cog.outl(f'OLDEST_ATTRS = "{dep[7:]}"')
#         break
# ]]]
OLDEST_ATTRS = "21.3.0"
# [[[end]]]


@nox.session
def cog(session: nox.Session) -> None:
    session.install("cogapp", "PyYAML")

    session.run(
        "cog", *session.posargs, "-r", "noxfile.py", ".github/workflows/ci.yml"
    )


@nox.session(allow_parallel=True)
def pre_commit(session: nox.Session) -> None:
    session.install("prek")

    session.run("prek", "run", "--all-files")


def _get_pkg(posargs: list[str]) -> tuple[str, list[str]]:
    """
    Allow `--installpkg path/to/wheel.whl` to be passed.
    """
    posargs = list(posargs)

    try:
        i = posargs.index("--installpkg")
        pkg = posargs[i + 1]
        del posargs[i : i + 2]
    except ValueError:
        pkg = "."

    return pkg, posargs


@nox.session(python=RUN_UNDER_COVERAGE, tags=["tests"], allow_parallel=True)
def tests_cov(session: nox.Session) -> None:
    pkg, posargs = _get_pkg(session.posargs)
    session.install(pkg, "--group", "cov")

    session.run("coverage", "run", "-m", "pytest", *posargs)


@nox.session(python=NOT_COVERAGE, tags=["tests"], allow_parallel=True)
def tests(session: nox.Session) -> None:
    pkg, posargs = _get_pkg(session.posargs)
    session.install(pkg, "--group", "tests")

    session.run("pytest", *posargs)


@nox.session(python=OLDEST_PYTHON, tags=["tests"], allow_parallel=True)
def tests_oldest_attrs(session: nox.Session) -> None:
    pkg, posargs = _get_pkg(session.posargs)
    session.install(pkg, "--group", "cov", f"attrs=={OLDEST_ATTRS}")

    session.run("coverage", "run", "-m", "pytest", *posargs)


@nox.session(requires=["tests_cov", "tests", "tests_oldest_attrs"])
def coverage_report(session: nox.Session) -> None:
    session.install("coverage")

    session.run("coverage", "combine")
    session.run("coverage", "report", "--fail-under=100")


@nox.session(tags=["typing"], allow_parallel=True)
def mypy(session: nox.Session) -> None:
    session.install(".", "mypy")

    session.run("mypy", "typing_tests")


@nox.session(tags=["typing"], allow_parallel=True)
def pyrefly(session: nox.Session) -> None:
    session.install(".", "pyrefly", "boto3")

    session.run("pyrefly", "check")


@nox.session(tags=["typing"], allow_parallel=True)
def ty(session: nox.Session) -> None:
    session.install(".", "ty", "boto3")

    session.run("ty", "check", "typing_tests")


@nox.session(python=DOCS_PYTHON)
def docs(session: nox.Session) -> None:
    if session.posargs and session.posargs[0] == "watch":
        session.install("-e", ".", "--group", "docs", "watchfiles")
        session.run(
            "watchfiles",
            "--ignore-paths",
            "docs/_build",
            "python -Im sphinx "
            "-T -E "
            "-W --keep-going "
            "-b html "
            "-d docs/_build/doctrees "
            "-D language=en "
            "-n "
            "docs "
            "docs/_build/html",
        )
        return

    session.install(".", "--group", "docs")

    dest = Path(os.environ.get("READTHEDOCS_OUTPUT", "docs/_build")) / "html"

    for cmd in (
        [session.posargs[0]] if session.posargs else ["html", "doctest"]
    ):
        session.run(
            "python", "-m", "sphinx",
            "-T", "-E",
            "-W", "--keep-going",
            "-b", cmd,
            "-d", "docs/_build/doctrees",
            "-D", "language=en",
            "-n",
            "docs",
            dest,
        )  # fmt: skip
    session.run("python", "-m", "doctest", "README.md")
