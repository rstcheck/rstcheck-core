"""Docutils helper functions."""

from __future__ import annotations

import importlib
import logging
import re
import typing as t

import docutils.nodes
import docutils.parsers.rst.directives
import docutils.parsers.rst.roles
import docutils.transforms
import docutils.utils
import docutils.writers

from . import _extras

logger = logging.getLogger(__name__)


REFERENCE_ROLES = ("any", "numref", "ref", "std:numref", "std:ref")
"""Sphinx roles which reference hyperlink targets by name."""

_REFERENCE_ROLE_REGEX = re.compile(
    rf":(?:{'|'.join(REFERENCE_ROLES)}):`(?P<text>[^`]+)`", flags=re.IGNORECASE
)
_EXPLICIT_TITLE_REGEX = re.compile(r"^.+?\s*<(?P<target>[^<]*?)>$", flags=re.DOTALL)


class _MarkTargetReferenced(docutils.transforms.Transform):
    """Mark the hyperlink target named in the pending node as referenced.

    This is a transform, because the target can be defined after the reference. Names without a
    matching target are skipped, as the target can be defined in another file.
    """

    # NOTE: Must run before docutils' ``PropagateTargets`` (260) moves the names off the targets.
    default_priority = 250

    def apply(self) -> None:
        """Mark the target as referenced."""
        pending = t.cast("docutils.nodes.pending", self.startnode)
        target_id = self.document.nameids.get(pending.details["name"])
        target = self.document.ids.get(target_id) if target_id else None
        # NOTE: Sphinx does not resolve references to external targets, e.g. URLs.
        if isinstance(target, docutils.nodes.target) and "refuri" not in target:
            target.referenced = 1


def _note_reference(document: docutils.nodes.document, text: str) -> None:
    """Register the target of a reference role to be marked as referenced.

    :param document: Document containing the reference
    :param text: Content of the role, i.e. ``target`` or ``title <target>``
    """
    explicit_title = _EXPLICIT_TITLE_REGEX.match(text)
    target = explicit_title.group("target") if explicit_title else text
    name = docutils.nodes.fully_normalize_name(target)
    document.note_pending(docutils.nodes.pending(_MarkTargetReferenced, {"name": name}))


class IgnoredDirective(docutils.parsers.rst.Directive):
    """Stub for unknown directives."""

    has_content = True

    def run(self) -> list:  # type: ignore[type-arg]
        """Do nothing but note references, because the content is not parsed."""
        for match in _REFERENCE_ROLE_REGEX.finditer("\n".join(self.content)):
            _note_reference(self.state.document, match.group("text"))
        return []


def ignore_role(  # noqa: PLR0913, PLR0917
    name: str,  # noqa: ARG001
    rawtext: str,  # noqa: ARG001
    text: str,  # noqa: ARG001
    lineno: int,  # noqa: ARG001
    inliner: docutils.parsers.rst.states.Inliner,  # noqa: ARG001
    options: t.Mapping[str, t.Any] | None = None,  # noqa: ARG001
    content: t.Sequence[str] | None = None,  # noqa: ARG001
) -> tuple[
    t.Sequence[docutils.nodes.reference], t.Sequence[docutils.nodes.reference]
]:  # pragma: no cover
    """Stub for unknown roles."""
    return ([], [])


def ignore_reference_role(  # noqa: PLR0913, PLR0917
    name: str,
    rawtext: str,
    text: str,
    lineno: int,
    inliner: docutils.parsers.rst.states.Inliner,
    options: t.Mapping[str, t.Any] | None = None,
    content: t.Sequence[str] | None = None,
) -> tuple[t.Sequence[docutils.nodes.reference], t.Sequence[docutils.nodes.reference]]:
    """Stub for roles which reference hyperlink targets.

    Without it docutils reports the targets as not referenced.
    """
    _note_reference(inliner.document, docutils.utils.unescape(text))
    return ignore_role(name, rawtext, text, lineno, inliner, options, content)


def clean_docutils_directives_and_roles_cache() -> None:  # pragma: no cover
    """Clean docutils' directives and roles cache by reloading their modules.

    Reloads:
    - :py:mod:`docutils.parsers.rst.directives`
    - :py:mod:`docutils.parsers.rst.roles`
    """
    logger.info("Reload module docutils.parsers.rst.directives/roles")
    importlib.reload(docutils.parsers.rst.directives)
    importlib.reload(docutils.parsers.rst.roles)


def ignore_directives_and_roles(directives: list[str], roles: list[str]) -> None:
    """Ignore directives and roles in docutils.

    :param directives: Directives to ignore
    :param roles: Roles to ignore
    """
    for directive in directives:
        docutils.parsers.rst.directives.register_directive(directive, IgnoredDirective)

    for role in roles:
        docutils.parsers.rst.roles.register_local_role(
            role, ignore_reference_role if role in REFERENCE_ROLES else ignore_role
        )


class CodeBlockDirective(docutils.parsers.rst.Directive):
    """Code block directive."""

    has_content = True
    optional_arguments = 1

    def run(self) -> list[docutils.nodes.literal_block]:
        """Run directive.

        :return: Literal block
        """
        try:
            language = self.arguments[0]
        except IndexError:
            language = ""
        code = "\n".join(self.content)
        literal = docutils.nodes.literal_block(code, code)
        literal["classes"].append("code-block")
        literal["language"] = language
        return [literal]


def register_code_directive(
    *,
    ignore_code_directive: bool = False,
    ignore_codeblock_directive: bool = False,
    ignore_sourcecode_directive: bool = False,
) -> None:
    """Optionally register code directives.

    :param ignore_code_directive: If "code" directive should be ignored,
        so that the code block will not be checked; defaults to :py:obj:`False`
    :param ignore_codeblock_directive: If "code-block" directive should be ignored,
        so that the code block will not be checked; defaults to :py:obj:`False`
    :param ignore_sourcecode_directive: If "sourcecode" directive should be ignored,
        so that the code block will not be checked; defaults to :py:obj:`False`
    """
    if not _extras.SPHINX_INSTALLED:
        if ignore_code_directive is False:
            logger.debug("Register custom directive for 'code'.")
            docutils.parsers.rst.directives.register_directive("code", CodeBlockDirective)
        # NOTE: docutils maps `code-block` and `sourcecode` to `code`
        if ignore_codeblock_directive is False:
            logger.debug("Register custom directive for 'code-block'.")
            docutils.parsers.rst.directives.register_directive("code-block", CodeBlockDirective)
        if ignore_sourcecode_directive is False:
            logger.debug("Register custom directive for 'sourcecode'.")
            docutils.parsers.rst.directives.register_directive("sourcecode", CodeBlockDirective)
