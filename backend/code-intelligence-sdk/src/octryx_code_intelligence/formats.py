"""File types supported by the index adapters."""

__all__ = ["CODE_SUFFIXES", "DEFAULT_NAMES", "DEFAULT_SUFFIXES", "RESOURCE_SUFFIXES"]

DEFAULT_SUFFIXES = frozenset(
    ".py .ts .tsx .js .jsx .go .java .c .h .cc .cpp .hpp .json .jsonc .yaml .yml .sql .tpl"
    " .ini .cfg .cnf .conf .properties .toml .xml .xsd .xsl .xslt .wsdl .pom .config"
    " .csproj .vbproj .fsproj .props .targets .nuspec .jrxml"
    " .sh .bash .zsh .ksh .ps1 .psm1 .bat .cmd .md .markdown".split()
)
DEFAULT_NAMES = (
    "Kustomization",
    "requirements*.txt",
    "requirements*.in",
    "constraints*.txt",
    "constraints*.in",
    ".gitattributes",
)

CODE_SUFFIXES = frozenset(".py .ts .tsx .js .jsx .go .java .c .h .cc .cpp .hpp".split())
RESOURCE_SUFFIXES = DEFAULT_SUFFIXES - CODE_SUFFIXES
