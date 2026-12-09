from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("lanmsg")
except PackageNotFoundError:  # pragma: no cover
    __version__ = "0.0.0"

DISCLAIMER = (
    "Provided as-is, no warranty. Authors/hosts not responsible for any use or misuse. "
    "You are responsible for following applicable laws and network policies. "
    "Messages are end-to-end encrypted with your frequency; the host can see who connects, "
    'and may tune in to read a frequency - clients always see "visible to host" when they do.'
)
