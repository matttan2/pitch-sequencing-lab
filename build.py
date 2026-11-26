"""Publish the existing frontend to Vercel's static asset directory."""

from shutil import copytree

from common import ROOT


if __name__ == "__main__":
    copytree(ROOT / "web", ROOT / "public", dirs_exist_ok=True)
