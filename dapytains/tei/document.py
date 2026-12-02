from saxonche import PyXPathProcessor

from dapytains.tei.citeStructure import CiteStructureParser, CitableUnit
from dapytains.processor import get_xpath_proc, get_processor, saxonlib
from typing import Optional, List, Tuple, Dict, Union
from lxml.etree import fromstring, tostring, ElementTree, ElementBase
from lxml.objectify import Element, SubElement, StringElement, ObjectifiedElement
from lxml import objectify
import re
from xml.sax.saxutils import unescape
from dapytains.errors import UnknownTreeName

COPY_UNTIL_END = -1
_namespace = re.compile(r"Q{(?P<namespace>[^}]+)}(?P<tagname>.+)")
_ID_REF = re.compile(r'#([\w.\-:]+)')
_XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


def _collect_id_refs(element: Element) -> set:
    """All #fragment values referenced in any attribute of the element tree."""
    refs = set()
    for node in element.iter():
        for value in node.attrib.values():
            refs.update(_ID_REF.findall(value))
    return refs


def _collect_xml_ids(element: Element) -> set:
    """All @xml:id values declared anywhere in the element tree."""
    ids = set()
    for node in element.iter():
        xml_id = node.get(_XML_ID)
        if xml_id:
            ids.add(xml_id)
    return ids


def _filter_standoff(element: Element, passage_refs: set, passage_xml_ids: set) -> bool:
    """Recursively prune standOff in-place, keeping only relevant elements.

    An element is kept (returns True) when:
    - its @xml:id is in passage_refs  (passage points to it), or
    - any of its attribute values reference an id in passage_xml_ids
      (it points to a passage element, e.g. target="#w55"), or
    - at least one of its descendants satisfies either condition.

    Call after the fixed-point expansion of passage_refs so that transitive
    standOff→standOff references (e.g. @ana="#fs05") are already folded in.
    """
    own_id = element.get(_XML_ID)
    if own_id and own_id in passage_refs:
        return True
    for value in element.attrib.values():
        if any(ref in passage_xml_ids for ref in _ID_REF.findall(value)):
            return True
    keep = False
    for child in list(element):
        if _filter_standoff(child, passage_refs, passage_xml_ids):
            keep = True
        else:
            element.remove(child)
    return keep


def xpath_split(string: str) -> List[str]:
    return [x for x in re.split(r"/(/?[^/]+)", string) if x]


def xpath_walk(xpath: List[str]) -> Tuple[str, List[str], List[str]]:
    """ Format at XPath for perform XPath

    :param xpath: XPath element lists
    :return: Tuple where the first element is an XPath representing the next node to retrieve and the second the list \
    of other elements to find
    """
    if len(xpath) > 1:
        current, queue = xpath[0], xpath[1:]
        current_filled = "./{}[./{}]".format(
            current,
            "/".join(queue)
        )
    else:
        current_filled, queue = "./{}".format(xpath[0]), []

    return current_filled, queue, [xpath[0]] if len(xpath) > 1 else []


def is_traversing_xpath(xpath_proc: saxonlib.PyXPathProcessor, xpath: str) -> bool:
    """ Check if an XPath is traversing more than one level

    :param xpath_proc: XPath processor with context already set to the parent node
    :param xpath:
    :return:
    """
    if xpath.startswith(".//"):
        # If the XPath starts with .//, we try to see if we have a direct child that matches
        drct_xpath = xpath.replace(".//", "./", 1)
        if xpath_proc.effective_boolean_value(f"head({xpath}) is head({drct_xpath})"):
            return False
        return True
    return False


def xpath_walk_step(parent: saxonlib.PyXdmNode, xpath: str, processor: saxonlib.PySaxonProcessor
                    ) -> Tuple[saxonlib.PyXdmItem, bool]:
    """ Perform an XPath on an element to find a child that is part of the XPath.
    If the child is a direct member of the path, returns a False boolean indicating to move
        onto the next element.
    If the child is not directly mentioned in the path (such as through //xpath),
        provide a true boolean indicating that the XPath that was run is still valid.

    :param parent: XML Node on which to perform XPath
    :param xpath: XPath to run
    :return: (Result, Validity of the original XPath)
    """
    xpath_proc = get_xpath_proc(parent, processor=processor)
    # We check first for loops, because that changes the xpath
    if xpath.startswith(".//"):
        if is_traversing_xpath(xpath_proc, xpath):
            return xpath_proc.evaluate_single(f"./*[{xpath}]"), True
        else:
            return xpath_proc.evaluate_single(xpath), False
    else:
        return xpath_proc.evaluate_single(xpath), False


def _get_text(context, xpath: str, processor: saxonlib.PySaxonProcessor) -> Optional[str]:
    _xq = processor.new_xquery_processor()
    _xq.set_context(xdm_item=context)
    return _xq.run_query_to_string(query_text=(
        "declare namespace output = 'http://www.w3.org/2010/xslt-xquery-serialization';"
        "declare option output:omit-xml-declaration 'yes';"
        f"{xpath}"
    ))


def _get_sibling_xpath(node_xpath: str, prefix: str = ".", ancestor: str = "") -> str:
    if node_xpath == "node()":
        return "./following-sibling::node()"

    # head(): several siblings can match the boundary xpath (e.g. every later chapter contains
    # a section n="2"), and only the nearest one bounds the passage.
    return (f"let $end := head(following-sibling::node()[{prefix}/descendant-or-self::{node_xpath}]) "
            f"return (./following-sibling::node() [. << $end])")


def _add_space_tail(element: ElementBase, node: saxonlib.PyXdmNode, processor: saxonlib.PySaxonProcessor) -> None:
    """ This function reintroduces whitespace between nodes. We use xQuery processor which does not strip space..."""
    if node.node_kind_str == "text":
        return

    if len(node.children) and node.children[0] is not None:
        possible_indent: saxonlib.PyXdmNode = node.children[0]
        if possible_indent.node_kind_str == "text" and not (element.text and element.text.strip()):
            if content := _get_text(possible_indent, ".", processor=processor):
                if not content.strip():
                    if hasattr(element, "_setText"):
                        element._setText(content)
                    else:
                        element.text = unescape(content)

    if element.tail is None or len(element.tail) == 0:
        tail = _get_text(node, "following-sibling::node()[1]", processor=processor)
        if tail is not None and not tail.strip():
            element.tail = unescape(tail)


def _prune(node: saxonlib.PyXdmNode, milestone: str, processor: saxonlib.PySaxonProcessor) -> str:
    xq = processor.new_xquery_processor()
    xq.set_context(xdm_item=node)
    query = """declare namespace output = 'http://www.w3.org/2010/xslt-xquery-serialization';
declare default element namespace 'http://www.tei-c.org/ns/1.0';
declare option output:omit-xml-declaration 'yes';
declare function local:prune($node) {
  if ($node instance of element()) then
    let $before := $node/node()[. << $node/descendant-or-self::"""+milestone+"""[1]]
    return  (: Missing return here :)
      if (not($node/descendant-or-self::"""+milestone+""")) then $node
      else element {name($node)} {
        $node/@*,  (: Preserve attributes :)
        for $child in $before return local:prune($child)  (: Recursively process children :)
      }
  else $node  (: Preserve text, comments, etc. :)
};
local:prune(.)"""
    x = xq.run_query_to_string(query_text=query)
    return x


def _prune_at_node(
        node: saxonlib.PyXdmNode,
        boundary: saxonlib.PyXdmNode,
        processor: saxonlib.PySaxonProcessor
) -> str:
    """ Same as _prune, but cuts at a concrete boundary node rather than at the first node
    matching a tag/attribute based xpath fragment: the same fragment (e.g. a section n="2")
    usually occurs in many places in a document, while the node does not. """
    xq = processor.new_xquery_processor()
    xq.set_context(xdm_item=node)
    xq.set_parameter("boundary", boundary)
    query = """declare namespace output = 'http://www.w3.org/2010/xslt-xquery-serialization';
declare default element namespace 'http://www.tei-c.org/ns/1.0';
declare option output:omit-xml-declaration 'yes';
declare variable $boundary external;
declare function local:prune($node, $b) {
  if ($node instance of element()) then
    if (empty($node/descendant-or-self::node() intersect $b)) then $node
    else element {name($node)} {
      $node/@*,
      for $child in $node/node()[. << $b] return local:prune($child, $b)
    }
  else $node
};
local:prune(., $boundary)"""
    return xq.run_query_to_string(query_text=query)


def copy_node(
        node: saxonlib.PyXdmNode,
        processor: saxonlib.PySaxonProcessor,
        include_children=False,
        parent: Optional[Element] = None,
        remove_milestone: Optional[Union[str, int]] = None
):
    """ Copy an XML Node

    :param node: Etree Node
    :param include_children: Copy children nodes if set to True
    :param parent: Append copied node to parent if given
    :param include_spaces: Include the tailing spaces
    :return: New Element
    """
    if include_children:
        # We simply go from the element as a string to an element as XML.
        # We need to workaround false indentation through this xQuery
        if isinstance(remove_milestone, saxonlib.PyXdmNode):
            element = _prune_at_node(node, remove_milestone, processor=processor)
        elif isinstance(remove_milestone, str):
            element = _prune(node, remove_milestone, processor=processor)
        else:
            xq = processor.new_xquery_processor()
            xq.set_context(xdm_item=node)
            element = xq.run_query_to_string(query_text=(
                "declare namespace output = 'http://www.w3.org/2010/xslt-xquery-serialization';"
                "declare option output:omit-xml-declaration 'yes';"
                "."
            ))
        if element.startswith("<"):
            element = fromstring(element)
            if parent is not None:
                parent.append(element)
            _add_space_tail(element, node, processor=processor)
            return element
        elif parent is not None:
            existing = parent.getchildren()
            if not existing:
                if not isinstance(parent, (StringElement, ObjectifiedElement)):
                    parent.text = unescape((parent.text or "") + element)
            else:
                existing[-1].tail = unescape(element)
            return parent

    if node is None:
        raise TypeError("A None element has been provided to copy-node")

    attribs = {
        attr.name.replace("Q{", "{"): attr.string_value  # Q{ => xml:id
        for attr in node.attributes
    }
    namespace, node_name = _namespace.match(node.name).groups()

    kwargs = dict(
        _tag=node_name,
        nsmap={None: namespace},
        **attribs  # Somehow, using that instead of attribs will
                   # force SubElement to create a <text> tag instead of text()
    )

    if parent is not None:
        element = SubElement(parent, **kwargs)
        _add_space_tail(element, node, processor=processor)
    else:
        element = Element(**kwargs)

    return element


def normalize_xpath(xpath: List[str]) -> List[str]:
    """ Normalize XPATH split around slashes

    :param xpath: List of xpath elements
    :type xpath: [str]
    :return: List of refined xpath
    :rtype: [str]
    """
    new_xpath = []
    for x in range(0, len(xpath)):
        if x > 0 and len(xpath[x-1]) == 0:
            new_xpath.append("/"+xpath[x])
        elif len(xpath[x]) > 0:
            new_xpath.append(xpath[x])
    # A "." step (from a child citeStructure matching ".//something") selects the node we are
    # already on: keeping it would copy that node twice in the reconstructed tree.
    return [step for step in new_xpath if step.strip("/") != "."]


def reverse_ancestor(xpaths: List[str]) -> str:
    strip = re.compile(r"^([./]+)")
    # A step such as "." (produced by a citeStructure whose child match starts with ".//")
    # carries no ancestor constraint: stripping it leaves nothing, and keeping it would
    # generate the invalid "[ancestor::]".
    xpaths = [stripped for stripped in (strip.sub("", xpath) for xpath in xpaths) if stripped]
    if not xpaths:
        return ""
    here = f"[ancestor::{xpaths[0]}{reverse_ancestor(xpaths[1:]) if len(xpaths) > 1 else ''}]"
    return here


def _treat_siblings(
        context_node: saxonlib.PyXdmNode,
        last_node: ElementBase,
        xpath: Union[str, saxonlib.PyXdmNode],
        processor: saxonlib.PySaxonProcessor,
        ancestor_list: Optional[List[str]] = None
) -> Optional[ElementBase]:
    """ Copies siblings of the nodes that needs to be copied as content

    :param context_node: Node against which xPath are run
    :param last_node: Node on which data is created
    :param xpath: xPath of the sibling, or a concrete node acting as an exclusive upper bound
        (used for milestone-mode column/line boundaries, where a tag/attribute based xpath
        fragment would not reliably identify the right occurrence)
    :param prefix: Ancestor path for the sibling at this point
    """
    xproc = get_xpath_proc(context_node, processor=processor)

    if isinstance(xpath, saxonlib.PyXdmNode):
        xproc.declare_variable("__boundary")
        xproc.set_parameter("__boundary", xpath)
        # "<<" compares start positions, so a sibling that *contains* the boundary also
        # matches: it is excluded here and copied (pruned) below instead.
        next_nodes = xpath_eval(
            xproc,
            "./following-sibling::node()[. << $__boundary]"
            "[empty(descendant::node() intersect $__boundary)]"
        )
        for node in next_nodes:
            if node.node_kind_str == "text":
                if not last_node.tail:
                    last_node.tail = unescape(_get_text(node, ".", processor=processor))
            else:
                last_node = copy_node(node, include_children=True, parent=last_node.getparent(), processor=processor)

        # The boundary can sit inside a following sibling (e.g. the next section starts in the
        # middle of the next <p>): that sibling is not "<< boundary", so it is copied here,
        # pruned at the boundary.
        sibling_with_data = xproc.evaluate_single(
            "./following-sibling::node()[descendant::node() intersect $__boundary]"
        )
        if sibling_with_data is not None:
            pruned = copy_node(
                sibling_with_data,
                include_children=True,
                parent=last_node.getparent(),
                remove_milestone=xpath,
                processor=processor
            )
            # Nothing of that sibling belongs to the passage (the boundary is its very first
            # content): drop the empty shell rather than emitting it.
            if pruned is not None and not "".join(pruned.itertext()):
                parent = pruned.getparent()
                if parent is not None:
                    parent.remove(pruned)
        return last_node

    loc_xpath = "node()" if xpath == COPY_UNTIL_END else xpath
    if ancestor_list:
        loc_xpath += f"{reverse_ancestor(ancestor_list[::-1])}"

    if xproc.effective_boolean_value(f"not(following-sibling::node()[descendant-or-self::{loc_xpath}] or .//{loc_xpath})"):
        new_xpath = _get_sibling_xpath("node()")
    else:
        new_xpath = _get_sibling_xpath(loc_xpath)

    next_nodes = xpath_eval(xproc, new_xpath)
    for node in next_nodes:
        if node.node_kind_str == "text":
            if not last_node.tail:
                last_node.tail = unescape(_get_text(node, ".", processor=processor))
        else:
            if xpath != "node()":
                last_node = copy_node(
                    node,
                    include_children=True,
                    parent=last_node.getparent(),
                    remove_milestone=xpath,
                    processor=processor
                )
            else:
                last_node = copy_node(node, include_children=True, parent=last_node.getparent(), processor=processor)

    if next_nodes and loc_xpath != "node()":
        sibling_with_data = xproc.evaluate_single(f"following-sibling::node()[descendant::{loc_xpath}]")
        if sibling_with_data is not None:
            copy_node(
                sibling_with_data,
                include_children=True,
                parent=last_node.getparent(),
                remove_milestone=xpath,
                processor=processor
            )


def _copy_milestone_anchors(
        xpath_proc: PyXPathProcessor,
        result_start: saxonlib.PyXdmNode,
        anchors: List[saxonlib.PyXdmNode],
        new_tree: Element,
        processor: saxonlib.PySaxonProcessor
) -> None:
    """ Copy citation-anchoring milestone nodes (e.g. <cb/>) into the reconstructed tree.

    A milestone-nested reference resolves to its deepest node only (e.g. the <lb/>), while
    the milestones carrying the passage's citation identity (the <cb/> of "this column") sit
    before it in the document as siblings, not ancestors. At each reconstruction level, copy
    the anchors that are direct children of the current root and precede the start node;
    anchors sitting deeper along the path are copied by the deeper recursion levels. An
    anchor sealed inside an element that is not on the walked path (e.g. a <cb/> closing
    inside a previous wrapper) is not recovered.

    :param xpath_proc: XPath processor whose context is the current root
    :param result_start: Node the walk resolved at this level (start side)
    :param anchors: Milestone nodes of the start reference's ancestor units
    :param new_tree: Reconstructed copy of the current root
    """
    xpath_proc.declare_variable("__anchor")
    xpath_proc.declare_variable("__anchor_start")
    xpath_proc.set_parameter("__anchor_start", result_start)
    for anchor in anchors:
        xpath_proc.set_parameter("__anchor", anchor)
        if xpath_proc.effective_boolean_value("exists(./node()[. is $__anchor][. << $__anchor_start])"):
            copy_node(anchor, include_children=True, parent=new_tree, processor=processor)


def slice_between_milestones(
        start: saxonlib.PyXdmNode,
        boundary: Optional[saxonlib.PyXdmNode],
        anchors: List[saxonlib.PyXdmNode],
        processor: saxonlib.PySaxonProcessor
) -> Element:
    """ Extract the document-order slice [start, boundary) keeping the ancestors needed to hold it.

    Elements containing `start` or `boundary` are copied shallowly and walked; elements wholly
    inside the slice are copied as is; anything else is dropped. `anchors` (milestones carrying
    the citation identity, e.g. the <cb/> of the column) are kept wherever they appear on the way.
    """
    parameters = {"s": start, **({"b": boundary} if boundary is not None else {}),
                  **{f"a{i}": anchor for i, anchor in enumerate(anchors)}}
    declarations = "".join(f"declare variable ${name} external;" for name in parameters)
    anchor_seq = "(" + ", ".join(f"$a{i}" for i in range(len(anchors))) + ")"
    in_slice = "$n >> $s and " + ("$n << $b" if boundary is not None else "true()")
    holds_boundary = "$n/descendant::node()[. is $b]" if boundary is not None else "false()"
    query = f"""declare namespace output = 'http://www.w3.org/2010/xslt-xquery-serialization';
declare option output:omit-xml-declaration 'yes';
{declarations}
declare function local:in-slice($n as node()) as xs:boolean {{ {in_slice} }};
declare function local:holds($n as node()) as xs:boolean {{
  $n instance of element() and (
    (some $a in {anchor_seq} satisfies $n is $a) or $n is $s or $n/descendant::*[. is $s] or {holds_boundary}
  )
}};
declare function local:keeps($n as node()?) as xs:boolean {{
  exists($n) and (local:holds($n) or local:in-slice($n))
}};
declare function local:slice($n as node()) as node()* {{
  if ($n instance of element()) then
    if (some $a in {anchor_seq} satisfies $n is $a) then $n
    else if ($n is $s) then $n
    else if ($n/descendant::*[. is $s] or {holds_boundary}) then
      element {{node-name($n)}} {{ $n/@*, for $c in $n/node() return
        (: keep indentation: leading whitespace of a kept element and whitespace following a kept sibling, as the sibling-based extraction did :)
        if ($c instance of text() and normalize-space($c) = '' and not(local:in-slice($c))) then
          (if ((empty($c/preceding-sibling::node()) and exists($n/parent::*)) or local:keeps($c/preceding-sibling::node()[1])) then $c else ())
        else local:slice($c) }}
    else if (local:in-slice($n)) then $n
    else ()
  else if (local:in-slice($n)) then $n
  else ()
}};
local:slice($s/ancestor::*[last()])"""
    xq = processor.new_xquery_processor()
    xq.set_context(xdm_item=start)
    for name, node in parameters.items():
        xq.set_parameter(name, node)
    return fromstring(xq.run_query_to_string(query_text=query))


def xpath_eval(proc: PyXPathProcessor, xpath) -> List:
    return proc.evaluate(xpath) or []


def clean_xpath_for_following(current_xpath: str, traversing: bool) -> str:
    if traversing and current_xpath.startswith(".//"):
        return f"*[{current_xpath}]"
    elif not traversing and current_xpath.startswith(".//"):
        return current_xpath[3:]
    else:
        return current_xpath[2:]


def reconstruct_doc(
    root: saxonlib.PyXdmNode,
    start_xpath: List[str],
    processor: saxonlib.PySaxonProcessor,
    new_tree: Optional[Element] = None,
    end_xpath: Optional[List[str]] = None,
    start_siblings: Optional[Union[str, int]] = None,
    end_siblings: Optional[Union[str, int]] = None,
    copy_until: bool = False,
    start_anchors: Optional[List[saxonlib.PyXdmNode]] = None
) -> Element:
    """ Loop over passages to construct and increment new tree given a parent and XPaths

    :param root: Parent on which to perform xpath
    :param new_tree: Parent on which to add nodes
    :param start_xpath: List of xpath elements
    :type start_xpath: [str]
    :param end_xpath: List of xpath elements
    :type end_xpath: [str]
    :param start_siblings: If siblings of starts need to be captured, provide the XPATH here. If == COPY_UNTIL_END, copy until ends
    :param end_siblings: If siblings of end need to be captured, provide XPath here.  If == COPY_UNTIL_END, copy until ends
    :param start_anchors: Milestone nodes (e.g. <cb/>) anchoring the start reference's ancestor
        units, to be copied where they precede the start node (see _copy_milestone_anchors)
    :return: Newly incremented tree

    """
    current_start, queue_start, ancestor_start = xpath_walk(start_xpath)
    xpath_proc = get_xpath_proc(root, processor=processor)
    # There are too possibilities:
    #  1. What we call loop is when the first element that match this XPath, such as "//body", then we will need
    #     to loop over ./TEI, then ./text and finally we'll get out of the loop at body.
    #     Basically, in a loop, the XPath does not change until we reach the first element
    #     of the XPath (here ./body)
    #  2. The second option is that we do not loop. Simple he ?
    result_start, start_is_traversing = xpath_walk_step(root, current_start, processor=processor)

    current_end, queue_end = None, None

    if start_is_traversing is True:
        queue_start = start_xpath
        # If we loop and both xpath are the same,
        #    then we have the same current and queue
        if end_xpath == start_xpath:
            current_end, queue_end = current_start, queue_start

    # If we were not in any single edge case for end_xpath, run the xpath_walk
    if current_end is None:
        current_end, queue_end, ancestor_end = xpath_walk(end_xpath)

    # Here, we start by comparing both XPath, in case we have a single XPath
    current_1_is_current_2 = start_xpath == end_xpath
    # If they don't match, maybe an XPath comparison of both items will tell us more
    if not current_1_is_current_2:
        # If we don't, we do an XPath check
        current_1_is_current_2 = xpath_proc.effective_boolean_value(f"head({current_start}) is head({current_end})")

    # We check first whether we have the same root
    if current_1_is_current_2:

        # If we need to copy preceding node, because we got uneven weird things
        if new_tree is not None and copy_until:
            _sib_xpath = clean_xpath_for_following(current_start, start_is_traversing)
            for sibling in xpath_eval(
                    xpath_proc,
                    f"./node()[following-sibling::{_sib_xpath}]"
            ):
                copy_node(sibling, include_children=True, parent=new_tree, processor=processor)

        if start_anchors and new_tree is not None and result_start is not None:
            _copy_milestone_anchors(xpath_proc, result_start, start_anchors, new_tree, processor=processor)

        # We get the children if the XPath stops here
        # We copy the node we found
        copied_node = copy_node(
            result_start,
            include_children=len(queue_start) == 0,
            parent=new_tree,
            processor=processor
        )

        # Given that both XPath returns the same node, we still need to check if end is looping
        #   We optimize by avoiding this check when start and end are the same
        if start_xpath != end_xpath and is_traversing_xpath(xpath_proc, current_end):
            queue_end = end_xpath

        # If we have a child XPath, then continue the job
        if len(queue_start):
            reconstruct_doc(
                root=result_start,
                new_tree=copied_node,
                start_xpath=queue_start,
                end_xpath=queue_end,
                start_siblings=start_siblings,
                end_siblings=end_siblings, processor=processor,
                start_anchors=start_anchors
            )
        if start_siblings is not None:
            _treat_siblings(context_node=result_start, xpath=start_siblings, last_node=copied_node,
                            ancestor_list=ancestor_start, processor=processor)
        return copied_node
    else:
        # There is a situation where we do not have the same XPath, but we have the same node,
        # typically in // situations
        current_root_positional_path = generate_root_path(xpath_proc, f"self::node()")

        # We did not even have the same root, most likely because of a citeStructure match=//p use=n
        #  which leads to current_root_positional_path to be empty (because the xpath to the root
        #  is empty).
        if not current_root_positional_path:
            common_node = xpath_proc.evaluate_single("/*")
            new_tree = copy_node(
                common_node, processor=processor,
                include_children=False, parent=new_tree
            )

            # Given that both XPath returns the same node, we still need to check if end is looping
            #   We optimize by avoiding this check when start and end are the same
            if start_xpath != end_xpath and is_traversing_xpath(xpath_proc, current_end):
                queue_end = end_xpath

            reconstruct_doc(
                common_node,
                new_tree=new_tree,
                start_xpath=queue_start,
                end_xpath=queue_end,
                start_siblings=start_siblings,
                end_siblings=end_siblings,
                processor=processor,
                start_anchors=start_anchors
            )
            return new_tree

        # Otherwise, we check if we do not have similar node even if we don't have the same XPath
        xpath_length = len(current_root_positional_path)
        current_start_positional_path = generate_root_path(xpath_proc, f"{current_start}")
        current_end_positional_path = generate_root_path(xpath_proc, f"{current_end}")
        if current_start_positional_path[:xpath_length+1] == current_end_positional_path[:xpath_length+1]:
            common_node = xpath_proc.evaluate_single("".join(current_start_positional_path[:xpath_length+1]))
            new_tree = copy_node(
                common_node, processor=processor,
                include_children=False, parent=new_tree
            )

            # Given that both XPath returns the same node, we still need to check if end is looping
            #   We optimize by avoiding this check when start and end are the same
            if start_xpath != end_xpath and is_traversing_xpath(xpath_proc, current_end):
                queue_end = end_xpath

            new_tree = reconstruct_doc(
                common_node,
                new_tree=new_tree,
                start_xpath=queue_start,
                end_xpath=queue_end,
                start_siblings=start_siblings,
                end_siblings=end_siblings,
                processor=processor,
                start_anchors=start_anchors
            )
            return new_tree

        # If we still don't have the same children as a result of start and end,
        #   We make sure to retrieve the element at the end of 2
        result_end, end_is_traversing = xpath_walk_step(root, current_end, processor=processor)
        # If end_xpath results in a loop, then loop end_xpath
        if end_is_traversing:
            queue_end = end_xpath

        if start_anchors and new_tree is not None and result_start is not None:
            _copy_milestone_anchors(xpath_proc, result_start, start_anchors, new_tree, processor=processor)

        # We start by copying start.
        parent_start = copy_node(
            result_start,
            include_children=len(queue_start) == 0,
            parent=new_tree,
            processor=processor
        )
        # If we have a queue, we run the queue
        if queue_start:
            if end_siblings is not None and start_siblings is None:
                # We have an end_siblings elsewhere, what we want is to cover what we find below, and we take everything
                # but the next level !
                start_siblings = "node()"

            reconstruct_doc(
                result_start,
                new_tree=parent_start,
                start_xpath=queue_start,
                end_xpath=queue_start,
                start_siblings=start_siblings,
                processor=processor,
                start_anchors=start_anchors
            )

        # We look for siblings between start and end matches. When both ends are already
        # resolved to concrete nodes, bind them as parameters and compare by document order,
        # rather than re-deriving a tag/position-based xpath fragment: a position() predicate
        # (e.g. "lb[2]") is not safe to reuse as a relative preceding/following-sibling step,
        # since its meaning ("2nd node of that name") is re-evaluated per candidate context,
        # not globally.
        if result_start is not None and result_end is not None:
            xpath_proc.declare_variable("__range_start")
            xpath_proc.set_parameter("__range_start", result_start)
            xpath_proc.declare_variable("__range_end")
            xpath_proc.set_parameter("__range_end", result_end)
            for sibling in xpath_eval(xpath_proc, "./node()[. >> $__range_start][. << $__range_end]"):
                copy_node(sibling, include_children=True, parent=new_tree, processor=processor)
        else:
            # For this reason, we need to change matching xpath (ie. ./div[position()=1]) into
            # compatible suffixes with preceding-sibling or following-sibling.
            sib_current_start = clean_xpath_for_following(current_start, start_is_traversing)
            sib_current_end = clean_xpath_for_following(current_end, end_is_traversing)
            for sibling in xpath_eval(xpath_proc, f"./node()[preceding-sibling::{sib_current_start} and following-sibling::{sib_current_end}]"):
                copy_node(sibling, include_children=True, parent=new_tree, processor=processor)

        # Here we reached the end, logically.
        node = copy_node(node=result_end, include_children=len(queue_end) == 0, parent=new_tree, processor=processor)

        if queue_end:
            # Check if the first element is the same as queue_end
            preview, *_ = xpath_walk(queue_end)
            xpath_proc.set_context(xdm_item=result_end)

            reconstruct_doc(
                root=result_end,
                new_tree=node,
                start_xpath=queue_end,
                end_xpath=queue_end,
                start_siblings=end_siblings,
                copy_until=not xpath_proc.effective_boolean_value(f"head(./element()[1]) is head({preview})"),
                processor=processor
            )
        if end_siblings is not None:
            _treat_siblings(context_node=result_end, xpath=end_siblings, last_node=node, ancestor_list=ancestor_end,
                            processor=processor)
    return new_tree


def generate_path(processor: PyXPathProcessor, xpath: str) -> str:
    """Generate the positional xpath of an element

    e.g. `generate_path(proc, "//p[@n='1'")` -> /TEI[1]/text[1]/body[1].../p[1]
    """
    return str(
        processor.evaluate_single(
            f"string-join(\n"
            f"          for $n in ({xpath}/ancestor-or-self::*)\n"
            f"          return\n"
            f"            concat('/', name($n), '[', 1 + count($n/preceding-sibling::*[name() = name($n)]), ']'),\n"
            f"          ''\n"
            f"        )"
        )
    )


def generate_root_path(processor: PyXPathProcessor, xpath: str) -> List[str]:
    """ Get the root element of the current path

    e.g. `generate_root_path(proc, "//p[@n='1'")` -> [/TEI[1]. /text[1], ....]
    """
    return list(map(str, xpath_eval(processor,
                                    f"          for $n in ({xpath}/ancestor-or-self::*)\n"
                                    f"          return\n"
                                    f"            concat('/', name($n), '[', 1 + count($n/preceding-sibling::*[name() = name($n)]), ']')"
                                    )))


class Document:
    def __init__(self, file_path: str, processor: Optional[saxonlib.PySaxonProcessor] = None):
        self.xml_processor = processor if isinstance(processor, saxonlib.PySaxonProcessor) else get_processor()
        self.xml = self.xml_processor.parse_xml(xml_file_name=file_path)
        self.xpath_processor = get_xpath_proc(elem=self.xml, processor=self.xml_processor)
        self.citeStructure: Dict[Optional[str], CiteStructureParser] = {}

        default = None
        for refsDecl in xpath_eval(self.xpath_processor, "/TEI/teiHeader/encodingDesc/refsDecl[./citeStructure]"):
            struct = CiteStructureParser(refsDecl, processor=self.xml_processor)

            self.citeStructure[refsDecl.get_attribute_value("n") or "default"] = struct

            if refsDecl.get_attribute_value("default") == "true" or default is None:
                default = refsDecl.get_attribute_value("n") or "default"

        self.default_tree: str = default

    def get_passage(
        self,
        ref_or_start: Optional[str],
        end: Optional[str] = None,
        tree: Optional[str] = None,
        include_header: bool = False,
        include_standoff: bool = False,
    ) -> Element:
        """ Retrieve a given passage from the document

        :param ref_or_start: First element of a range or single ref
        :param end: End of a range
        :param tree: Name of a specific tree
        :param include_header: Prepend the full teiHeader to the result (default False)
        :param include_standoff: Append filtered standOff content to the result (default False).
            Three reference directions are resolved:
            (1) passage → standOff: attributes such as @corresp/@ref in the passage pointing to
                standOff @xml:id values;
            (2) standOff → passage: @target/@from/@to etc. on standOff elements pointing to
                @xml:id values present in the passage;
            (3) transitive standOff → standOff: @ana and similar on already-included standOff
                elements (fixed-point expansion until stable).
            Note: when include_header is False, teiHeader entries referenced only from standOff
            (e.g. taxonomy categories via @ana) are not individually extracted.
        """
        if ref_or_start and not end:
            start, end = ref_or_start, None
        elif ref_or_start and end:
            start, end = ref_or_start, end
        elif ref_or_start is None and end is end:
            return fromstring(self.xml.to_string())
        else:
            raise ValueError("Start/End or Ref are necessary to get a passage")

        tree = tree or self.default_tree
        try:
            start_xpath = self.citeStructure[tree].generate_xpath(start)
        except KeyError:
            raise UnknownTreeName(tree)

        milestone_slice = self.citeStructure[tree].milestone_slice(start, end)
        if milestone_slice is not None:
            root = slice_between_milestones(*milestone_slice, processor=self.xml_processor)
            return self._finalize_passage(root, include_header, include_standoff)

        start_xpath_norm = normalize_xpath(xpath_split(start_xpath))
        start_sibling = None
        end_sibling = None

        # Milestone-nested start (e.g. a line under a <cb/>): the milestones that anchor its
        # ancestor units are siblings in the document, not ancestors, so the walk would skip
        # them. Resolve them now so reconstruct_doc can copy them where they belong.
        start_anchors = None
        if self.citeStructure[tree].is_milestone_nested(start):
            start_anchors = self.citeStructure[tree].milestone_anchors(start)

        if end:
            end_xpath = self.citeStructure[tree].generate_xpath(end)
            end_xpath_norm = normalize_xpath(xpath_split(end_xpath))
            if self.xpath_processor.effective_boolean_value(f"count({end_xpath}) and count({end_xpath}/node())=0"):
                next_ref = self.get_next(tree, end)
                if next_ref:
                    next_ref = next_ref.ref
                    # A concrete node is always preferable to a tag/attribute based xpath
                    # fragment: the fragment (e.g. `milestone[@unit='section'][@n='2']`) also
                    # matches every other chapter's section 2, which would push the boundary
                    # far beyond the end of the passage.
                    end_sibling = self.citeStructure[tree].resolve_node(next_ref)
                    if end_sibling is None:
                        next_ref_xpath = normalize_xpath(xpath_split(self.citeStructure[tree].generate_xpath(next_ref)))[-1]
                        end_sibling = next_ref_xpath.strip("/")
                elif (milestone_boundary := self.citeStructure[tree].get_next_milestone_boundary(end)) is not None:
                    end_sibling = milestone_boundary
                elif (unit_boundary := self.citeStructure[tree].get_next_unit_boundary(end)) is not None:
                    # No next sibling inside the parent unit (e.g. last section of a chapter):
                    # the passage still stops at the next unit of the same kind, not at the
                    # end of the document.
                    end_sibling = unit_boundary
                else:
                    end_sibling = COPY_UNTIL_END
        else:
            end_xpath_norm = start_xpath_norm
            if self.xpath_processor.effective_boolean_value(f"count({start_xpath}) and count({start_xpath}/node())=0"):
                next_ref = self.get_next(tree, start)
                if next_ref:
                    next_ref = next_ref.ref
                    # A concrete node is always preferable to a tag/attribute based xpath
                    # fragment: the fragment (e.g. `milestone[@unit='section'][@n='2']`) also
                    # matches every other chapter's section 2, which would push the boundary
                    # far beyond the end of the passage.
                    start_sibling = self.citeStructure[tree].resolve_node(next_ref)
                    if start_sibling is None:
                        next_ref_xpath = normalize_xpath(xpath_split(self.citeStructure[tree].generate_xpath(next_ref)))[-1]
                        start_sibling = next_ref_xpath.strip("/")
                elif (milestone_boundary := self.citeStructure[tree].get_next_milestone_boundary(start)) is not None:
                    start_sibling = milestone_boundary
                elif (unit_boundary := self.citeStructure[tree].get_next_unit_boundary(start)) is not None:
                    # No next sibling inside the parent unit (e.g. last section of a chapter):
                    # the passage still stops at the next unit of the same kind, not at the
                    # end of the document.
                    start_sibling = unit_boundary
                else:
                    start_sibling = COPY_UNTIL_END

        root = reconstruct_doc(
            self.xml,
            new_tree=None,
            start_xpath=start_xpath_norm,
            end_xpath=end_xpath_norm,
            start_siblings=start_sibling,
            end_siblings=end_sibling,
            processor=self.xml_processor,
            start_anchors=start_anchors
        )
        return self._finalize_passage(root, include_header, include_standoff)

    def _finalize_passage(self, root: Element, include_header: bool, include_standoff: bool) -> Element:
        """ Cleanup a reconstructed passage and add the optional teiHeader / standOff content. """
        objectify.deannotate(root, cleanup_namespaces=True)

        if include_header:
            xp = get_xpath_proc(self.xml, processor=self.xml_processor)
            header_nodes = xpath_eval(xp, "/TEI/teiHeader")
            if header_nodes:
                xq = self.xml_processor.new_xquery_processor()
                xq.set_context(xdm_item=header_nodes[0])
                header_str = xq.run_query_to_string(query_text=(
                    "declare namespace output = 'http://www.w3.org/2010/xslt-xquery-serialization';"
                    "declare option output:omit-xml-declaration 'yes';"
                    "."
                ))
                if header_str and header_str.startswith("<"):
                    root.insert(0, fromstring(header_str))

        if include_standoff:
            passage_refs = _collect_id_refs(root)
            passage_xml_ids = _collect_xml_ids(root)

            xp = get_xpath_proc(self.xml, processor=self.xml_processor)
            standoff_elems = []
            for so_node in xpath_eval(xp, "/TEI/standOff"):
                xq = self.xml_processor.new_xquery_processor()
                xq.set_context(xdm_item=so_node)
                so_str = xq.run_query_to_string(query_text=(
                    "declare namespace output = 'http://www.w3.org/2010/xslt-xquery-serialization';"
                    "declare option output:omit-xml-declaration 'yes';"
                    "."
                ))
                if so_str and so_str.startswith("<"):
                    standoff_elems.append(fromstring(so_str))

            if standoff_elems:
                # Fixed-point: expand all_refs until included standOff elements
                # reveal no further references (handles @ana and similar).
                all_refs = set(passage_refs)
                prev_size = -1
                while len(all_refs) != prev_size:
                    prev_size = len(all_refs)
                    for so_elem in standoff_elems:
                        for node in so_elem.iter():
                            own_id = node.get(_XML_ID)
                            is_relevant = (own_id and own_id in all_refs) or any(
                                ref in passage_xml_ids
                                for val in node.attrib.values()
                                for ref in _ID_REF.findall(val)
                            )
                            if is_relevant:
                                for val in node.attrib.values():
                                    all_refs.update(_ID_REF.findall(val))

                for so_elem in standoff_elems:
                    _filter_standoff(so_elem, all_refs, passage_xml_ids)
                    if len(so_elem) or so_elem.text:
                        root.append(so_elem)

        return root

    def get_passage(
        self,
        ref_or_start: Optional[str],
        end: Optional[str] = None,
        tree: Optional[str] = None,
        include_header: bool = False,
        include_standoff: bool = False,
    ) -> Element:
        """ Retrieve a given passage from the document

        :param ref_or_start: First element of a range or single ref
        :param end: End of a range
        :param tree: Name of a specific tree
        :param include_header: Prepend the full teiHeader to the result (default False)
        :param include_standoff: Append filtered standOff content to the result (default False).
            Three reference directions are resolved:
            (1) passage → standOff: attributes such as @corresp/@ref in the passage pointing to
                standOff @xml:id values;
            (2) standOff → passage: @target/@from/@to etc. on standOff elements pointing to
                @xml:id values present in the passage;
            (3) transitive standOff → standOff: @ana and similar on already-included standOff
                elements (fixed-point expansion until stable).
            Note: when include_header is False, teiHeader entries referenced only from standOff
            (e.g. taxonomy categories via @ana) are not individually extracted.
        """
        if ref_or_start and not end:
            start, end = ref_or_start, None
        elif ref_or_start and end:
            start, end = ref_or_start, end
        elif ref_or_start is None and end is end:
            return fromstring(self.xml.to_string())
        else:
            raise ValueError("Start/End or Ref are necessary to get a passage")

        tree = tree or self.default_tree
        try:
            start_xpath = self.citeStructure[tree].generate_xpath(start)
        except KeyError:
            raise UnknownTreeName(tree)

        milestone_slice = self.citeStructure[tree].milestone_slice(start, end)
        if milestone_slice is not None:
            root = slice_between_milestones(*milestone_slice, processor=self.xml_processor)
            return self._finalize_passage(root, include_header, include_standoff)

        start_xpath_norm = normalize_xpath(xpath_split(start_xpath))
        start_sibling = None
        end_sibling = None

        # Milestone-nested start (e.g. a line under a <cb/>): the milestones that anchor its
        # ancestor units are siblings in the document, not ancestors, so the walk would skip
        # them. Resolve them now so reconstruct_doc can copy them where they belong.
        start_anchors = None
        if self.citeStructure[tree].is_milestone_nested(start):
            start_anchors = self.citeStructure[tree].milestone_anchors(start)

        if end:
            end_xpath = self.citeStructure[tree].generate_xpath(end)
            end_xpath_norm = normalize_xpath(xpath_split(end_xpath))
            if self.xpath_processor.effective_boolean_value(f"count({end_xpath}) and count({end_xpath}/node())=0"):
                next_ref = self.get_next(tree, end)
                if next_ref:
                    next_ref = next_ref.ref
                    if self.citeStructure[tree].is_milestone_nested(next_ref):
                        end_sibling = self.citeStructure[tree].resolve_node(next_ref)
                    else:
                        next_ref_xpath = normalize_xpath(xpath_split(self.citeStructure[tree].generate_xpath(next_ref)))[-1]
                        end_sibling = next_ref_xpath.strip("/")
                elif (milestone_boundary := self.citeStructure[tree].get_next_milestone_boundary(end)) is not None:
                    end_sibling = milestone_boundary
                else:
                    end_sibling = COPY_UNTIL_END
        else:
            end_xpath_norm = start_xpath_norm
            if self.xpath_processor.effective_boolean_value(f"count({start_xpath}) and count({start_xpath}/node())=0"):
                next_ref = self.get_next(tree, start)
                if next_ref:
                    next_ref = next_ref.ref
                    if self.citeStructure[tree].is_milestone_nested(next_ref):
                        start_sibling = self.citeStructure[tree].resolve_node(next_ref)
                    else:
                        next_ref_xpath = normalize_xpath(xpath_split(self.citeStructure[tree].generate_xpath(next_ref)))[-1]
                        start_sibling = next_ref_xpath.strip("/")
                elif (milestone_boundary := self.citeStructure[tree].get_next_milestone_boundary(start)) is not None:
                    start_sibling = milestone_boundary
                else:
                    start_sibling = COPY_UNTIL_END

        root = reconstruct_doc(
            self.xml,
            new_tree=None,
            start_xpath=start_xpath_norm,
            end_xpath=end_xpath_norm,
            start_siblings=start_sibling,
            end_siblings=end_sibling,
            processor=self.xml_processor,
            start_anchors=start_anchors
        )
        return self._finalize_passage(root, include_header, include_standoff)

    def get_reffs(self, tree: Optional[str] = None):
        tree: CiteStructureParser = self.citeStructure[tree or self.default_tree]
        return tree.find_refs(root=self.xml, structure=tree.structure)

    def get_next(self, tree, unit) -> Optional[CitableUnit]:
        refs = self.get_reffs(tree)

        def _find(haystack, needle) -> Optional[Tuple[int, CitableUnit, List[CitableUnit]]]:
            for idx, r in enumerate(haystack):
                if r.ref == needle:
                    return idx, r, haystack
                else:
                    if c := _find(r.children, unit):
                        return c
            return None
        current_idx, current_unit, siblings = _find(refs, unit)
        if current_idx < len(siblings)-1:
            return siblings[current_idx+1]
        return None
