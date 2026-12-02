import os.path

import pytest

from dapytains.tei.citeStructure import CitableUnit
from dapytains.tei.document import Document
from lxml.etree import tostring

local_dir = os.path.join(os.path.dirname(__file__), "tei")


def test_single_passage():
    """Test that a single passage matching works"""
    doc = Document(f"{local_dir}/base_tei.xml")
    assert tostring(
        doc.get_passage("Luke 1:1"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '    <body>\n'
          '    <div n="Luke">\n'
          '        <div>\n'
          '            <div>Text</div>\n'
          '            </div>\n'
          '    </div>\n'
          '    </body>\n'
          '    </text>\n'
          '</TEI>')


def test_simple_range():
    """Test that a range with two different xpath work"""
    doc = Document(f"{local_dir}/base_tei.xml")
    assert tostring(
        doc.get_passage(ref_or_start="Luke 1:1", end="Luke 1#1"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '    <body>\n'
          '    <div n="Luke">\n'
          '        <div>\n'
          '            <div>Text</div>\n'
          '            <div>Text 2</div>\n'
          '            <l>Text 3</l>\n'
          '        </div>\n'
          '    </div>\n'
          '    </body>\n'
          '    </text>\n'
          '</TEI>')


def test_different_level_range():
    """Test that a range with two different xpath and two different level work"""
    doc = Document(f"{local_dir}/tei_with_two_traversing_with_n.xml")
    assert tostring(
        doc.get_passage(ref_or_start="Luke 1:1", end="Luke 1#3"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '    <body>\n'
          '    <div n="Luke">\n'
          '        <div n="1">\n'
          '            <div n="1">Text</div>\n'
          '            <div n="2">Text 2</div>\n'
          '            <lg>\n'
          '                <l n="1">Text 3</l>\n'
          '                <l n="2">Text 4</l>\n'
          '            </lg>\n'
          '            <l n="3">Text 5</l>\n'
          '        </div>\n'
          '    </div>\n'
          '    </body>\n'
          '    </text>\n'
          '</TEI>')

    assert tostring(
        doc.get_passage(ref_or_start="Luke 1:1", end="Luke 1#1"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '    <body>\n'
          '    <div n="Luke">\n'
          '        <div n="1">\n'
          '            <div n="1">Text</div>\n'
          '            <div n="2">Text 2</div>\n'
          '            <lg>\n'
          '                <l n="1">Text 3</l>\n'
          '                </lg>\n'
          '            </div>\n'
          '    </div>\n'
          '    </body>\n'
          '    </text>\n'
          '</TEI>')


def test_different_level_range_fails_on_position():
    doc = Document(f"{local_dir}/tei_with_two_traversing.xml")
    # This should fail, because //something[position()=3] does not go from one element to another. Yet another
    #   reason to NOT use it.
    with pytest.raises(TypeError):
        print(doc.get_passage(ref_or_start="Luke 1:1", end="Luke 1#3"))


def test_multiple_trees():
    """Check that having multiple trees work"""
    doc = Document(f"{local_dir}/multiple_tree.xml")
    assert tostring(
        doc.get_passage(tree=None, ref_or_start="I"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '        <body>\n'
          '            <div xml:id="div-a1" n="I">\n'
          '                <p>Lorem ipsum dolor sit amet.</p>\n'
          '            </div>\n'
          '            </body>\n'
          '    </text>\n'
          '</TEI>'), "Default works"
    assert tostring(
        doc.get_passage(tree="alpha", ref_or_start="div-002"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '        <body>\n'
          '            <div xml:id="div-002" n="1">\n'
          '                <p>Consectetur adipiscing elit.</p>\n'
          '            </div>\n'
          '            </body>\n'
          '    </text>\n'
          '</TEI>'), "Secondary works"
    assert tostring(doc.get_passage("div-002", tree="alpha"), encoding=str
                    ) == tostring(doc.get_passage("1", tree=None), encoding=str), "Both system work"
    assert tostring(doc.get_passage("1", tree=None), encoding=str
                    ) == tostring(doc.get_passage("1", tree="nums"), encoding=str), "Naming and default work"


def test_get_next_on_last():
    """Check that having multiple trees work"""
    doc = Document(f"{local_dir}/lb_same_ab.xml")
    assert tostring(
        doc.get_passage(tree=None, ref_or_start="5"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '<body>\n'
          '<div xml:lang="grc" type="edition" xml:space="preserve">\n'
          '<ab>\n'
          '<lb n="5"/>εὖ εἴη, ἐφιορκοῦντι δὲ τὰ ἐναντία.\n'
          '</ab>\n'
          '</div>\n'
          '</body>\n'
          '</text>\n'
          '</TEI>'), "Default works"
    assert tostring(
        doc.get_passage(tree=None, ref_or_start="4", end="5"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '<body>\n'
          '<div xml:lang="grc" type="edition" xml:space="preserve">\n'
          '<ab>\n'
          '<lb n="4"/>ἔχειν.  εὐορκοῦντι μέν μοι\n'
          '<lb n="5"/>εὖ εἴη, ἐφιορκοῦντι δὲ τὰ ἐναντία.\n'
          '</ab>\n'
          '</div>\n'
          '</body>\n'
          '</text>\n'
          '</TEI>'), "Default works"

    # And now uneven
    doc = Document(f"{local_dir}/lb_uneven_ab.xml")
    assert tostring(
        doc.get_passage(tree=None, ref_or_start="7"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '<body>\n'
          '<div xml:lang="grc" type="edition" xml:space="preserve">\n'
          '<ab>\n'
          '<w><lb n="7"/>εὖ</w> εἴη, ἐφιορκοῦντι δὲ τὰ ἐναντία.\n'
          '</ab>\n'
          '</div>\n'
          '</body>\n'
          '</text>\n'
          '</TEI>'), "Default works"
    assert tostring(
        doc.get_passage(tree=None, ref_or_start="6", end="7"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '<body>\n'
          '<div xml:lang="grc" type="edition" xml:space="preserve">\n'
          '<ab>\n'
          '<w><lb n="6"/>a</w> b\n'
          '<w><lb n="7"/>εὖ</w> εἴη, ἐφιορκοῦντι δὲ τὰ ἐναντία.\n'
          '</ab>\n'
          '</div>\n'
          '</body>\n'
          '</text>\n'
          '</TEI>'), "Default works"
    # And now uneven with an ending node
    doc = Document(f"{local_dir}/lb_uneven_ab_ending_node.xml")
    assert tostring(
        doc.get_passage(tree=None, ref_or_start="7"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '<body>\n'
          '<div xml:lang="grc" type="edition" xml:space="preserve">\n'
          '<ab>\n'
          '<w><lb n="7"/>εὖ</w> εἴη, ἐφιορκοῦντι δὲ τὰ ἐναντία.<span>There is something there<w>'
          'That never changes</w></span>\n'
          '</ab>\n'
          '</div>\n'
          '</body>\n'
          '</text>\n'
          '</TEI>'), "Default works"


def test_passage_simple():
    """Test that a single passage matching works"""
    doc = Document(f"{local_dir}/simple_doc.xml")
    assert tostring(
        doc.get_passage("1"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '        <body>\n'
          '            <div>\n'
          '                <p n="1">Lorem</p>\n'
          '                </div>\n'
          '        </body>\n'
          '    </text>\n'
          '</TEI>')


def test_passage_ranger_simple():
    """Test that a single range passage matching works"""
    doc = Document(f"{local_dir}/simple_doc.xml")
    assert tostring(
        doc.get_passage("2", "3"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '        <body>\n'
          '            <div>\n'
          '                <p n="2">Ipsum</p>\n'
          '                <p n="3">Dolorem</p>\n'
          '            </div>\n'
          '        </body>\n'
          '    </text>\n'
          '</TEI>')


def test_xml_entity():
    """Test that a single range passage matching works"""
    doc = Document(f"{local_dir}/xml_entity.xml")
    assert tostring(
        doc.get_passage("2", "3"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '        <body>\n'
          '            <div>\n'
          '                <p n="2">&amp; Ipsum</p>\n'
          '                <p n="3">Dolorem</p>\n'
          '            </div>\n'
          '        </body>\n'
          '    </text>\n'
          '</TEI>')
    doc = Document(f"{local_dir}/xml_entity_tail.xml")
    assert tostring(
        doc.get_passage("2", "3"), encoding=str
    ) == ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
          '        <body>\n'
          '            <div>\n'
          '                <p>\n'
          '                <lb n="2"/>&amp; Ipsum\n'
          '                <lb n="3"/>Dolorem &amp;\n'
          '                </p>\n'
          '            </div>\n'
          '        </body>\n'
          '    </text>\n'
          '</TEI>')


def _flat_refs(refs: list[CitableUnit]) -> list[str]:
    data = []
    for ref in refs:
        data.append(ref.ref)
        data.extend(_flat_refs(ref.children))
    return data


def test_ref_parsing_uneven_tree():
    """Test that a level that can contain data is not missed"""
    doc = Document(f"{local_dir}/uneven_parent_level.xml")
    assert _flat_refs(doc.get_reffs()) == ['Luke', 'Luke 1', 'Luke 1#1', 'Luke:1', 'Mark', 'Mark:1', 'Mark:2']


def test_milestone_cb_lb():
    """Test that nested self-closing milestones (e.g. <cb/> containing <lb/> siblings) work"""
    doc = Document(f"{local_dir}/cb_lb_milestones.xml")

    refs = doc.get_reffs()
    assert [(r.ref, [c.ref for c in r.children]) for r in refs] == [
        ("1", ["1.1", "1.2", "1.3", "1.4"]),
        ("2", ["2.1", "2.2", "2.3", "2.4"]),
    ]

    # Same @n value ("1") in both columns must resolve to different, disambiguated lines,
    # and each passage must carry the <cb/> milestone anchoring its column
    assert tostring(doc.get_passage("1.1"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n\n'
        '          <cb xml:id="c1" n="1"/>\n'
        '          <lb xml:id="c1l1" n="1"/>IMP CAESARI\n'
        '          </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )
    assert tostring(doc.get_passage("2.1"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n\n'
        '          <cb xml:id="c2" n="2"/>\n'
        '          <lb xml:id="c2l1" n="1"/>COS XIII P P\n'
        '          </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )

    # Last line of column 1 must not bleed into column 2's content
    assert tostring(doc.get_passage("1.4"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n\n'
        '          <cb xml:id="c1" n="1"/>\n'
        '          <lb xml:id="c1l4" n="4"/>TRIB POTESTATE X\n\n'
        '          </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )

    # A range crossing the column boundary should include both <cb/> milestones
    assert tostring(doc.get_passage("1.4", "2.1"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n\n'
        '          <cb xml:id="c1" n="1"/>\n'
        '          <lb xml:id="c1l4" n="4"/>TRIB POTESTATE X\n\n'
        '          <cb xml:id="c2" n="2"/>\n'
        '          <lb xml:id="c2l1" n="1"/>COS XIII P P\n'
        '          </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )


def test_milestone_cb_lb_split_ab():
    """Milestone columns living in separate <ab> containers, with lines wrapped in a <seg>:
    a range must carry each side's <cb/> anchor and truncate the wrapper at the end line."""
    doc = Document(f"{local_dir}/cb_lb_milestones_split_ab.xml")

    refs = doc.get_reffs()
    assert [(r.ref, [c.ref for c in r.children]) for r in refs] == [
        ("1", ["1.1", "1.2", "1.3", "1.4"]),
        ("2", ["2.1", "2.2", "2.3", "2.4"]),
    ]

    # The range starts at line 3, but column 1's <cb/> anchor must still be copied (lines 1-2
    # must not); on the end side, the <seg> wrapper is kept and cut after line 2.3.
    assert tostring(doc.get_passage("1.3", "2.3"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n\n'
        '          <cb xml:id="c1" n="1"/>\n'
        '          <lb xml:id="c1l3" n="3"/>PONTIFICI MAXIMO\n'
        '          <lb xml:id="c1l4" n="4"/>TRIB POTESTATE X\n'
        '        </ab>\n'
        '        <ab>\n'
        '          <cb xml:id="c2" n="2"/>\n'
        '          <lb xml:id="c2l1" n="1"/>COS XIII P P\n'
        '          <lb xml:id="c2l2" n="2"/>SENATVS POPVLVSQVE\n'
        '          <seg>\n'
        '          <lb xml:id="c2l3" n="3"/>ROMANVS\n'
        '          </seg>\n\n'
        '        </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )

    # Single ref inside the <seg>: the <cb/> anchor is a sibling of the wrapper, one level
    # above the line, and must still be copied.
    assert tostring(doc.get_passage("2.3"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n'
        '          <cb xml:id="c2" n="2"/>\n'
        '          <seg>\n'
        '          <lb xml:id="c2l3" n="3"/>ROMANVS\n'
        '          </seg>\n\n'
        '        </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )


def test_milestone_pb_cb_lb():
    """Test a 3-level manuscript milestone hierarchy: page (<pb/>) > column (<cb/>) > line (<lb/>)"""
    doc = Document(f"{local_dir}/pb_cb_lb_milestones.xml")

    assert _flat_refs(doc.get_reffs()) == [
        "1", "1.1", "1.1.1", "1.1.2", "1.2", "1.2.1", "1.2.2",
        "2", "2.1", "2.1.1", "2.1.2", "2.2", "2.2.1", "2.2.2",
    ]

    # Same @n values ("1"/"2") repeat for column and line across every page; each must resolve
    # to its own, disambiguated line, anchored by its own <pb/> and <cb/> milestones.
    assert tostring(doc.get_passage("1.1.1"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n\n'
        '          <pb xml:id="p1" n="1"/>\n'
        '          <cb xml:id="p1c1" n="1"/>\n'
        '          <lb xml:id="p1c1l1" n="1"/>alpha\n'
        '          </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )
    assert tostring(doc.get_passage("2.2.1"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n\n'
        '          <pb xml:id="p2" n="2"/>\n'
        '          <cb xml:id="p2c2" n="2"/>\n'
        '          <lb xml:id="p2c2l1" n="1"/>eta\n'
        '          </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )

    # Last line of the last column of page 1 stops before the next <pb/>: the passage ends at the
    # next milestone, which belongs to the following passage
    assert tostring(doc.get_passage("1.2.2"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n\n'
        '          <pb xml:id="p1" n="1"/>\n'
        '          <cb xml:id="p1c2" n="2"/>\n'
        '          <lb xml:id="p1c2l2" n="2"/>delta\n\n'
        '          </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )

    # A range crossing the page boundary should include the <pb/> and <cb/> milestones of
    # both sides
    assert tostring(doc.get_passage("1.2.2", "2.1.1"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="edition">\n'
        '        <ab>\n\n'
        '          <pb xml:id="p1" n="1"/>\n'
        '          <cb xml:id="p1c2" n="2"/>\n'
        '          <lb xml:id="p1c2l2" n="2"/>delta\n\n'
        '          <pb xml:id="p2" n="2"/>\n'
        '          <cb xml:id="p2c1" n="1"/>\n'
        '          <lb xml:id="p2c1l1" n="1"/>epsilon\n'
        '          </ab>\n'
        '      </div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )


def test_standoff_all_linking_cases():
    """include_standoff=True resolves three reference directions:
    (1) passage → standOff via @corresp/@ref,
    (2) standOff → passage via @target,
    (3) transitive standOff → standOff via @ana (fixed-point expansion).
    Only elements relevant to the retrieved passage (div n="1") are included.
    """
    doc = Document(f"{local_dir}/tei_with_standoff.xml")
    result = tostring(doc.get_passage("1", include_standoff=True), encoding=str)

    # passage content
    assert 'xml:id="w1"' in result
    assert 'xml:id="w7"' not in result        # div n="2" excluded from passage

    # case 1: passage → standOff
    assert 'xml:id="LATL"' in result           # corresp="#LATL" in passage
    assert 'xml:id="LBHM"' in result           # corresp="#LBHM" in passage
    assert 'xml:id="MLK"' in result            # ref="#MLK" in passage
    assert 'xml:id="LDAL"' not in result       # referenced only from div n="2"
    assert 'xml:id="JFK"' not in result        # not referenced from passage

    # case 2: standOff → passage
    assert 'target="#w1"' in result            # w1 has xml:id in passage
    assert 'target="#w2"' in result
    assert 'target="#w3"' in result
    assert 'target="#w7"' not in result        # w7 not in passage

    # case 3: transitive standOff → standOff
    assert 'xml:id="pos-NNP"' in result        # @ana on included spans
    assert 'xml:id="pos-JJ"' not in result     # @ana only on excluded span (target="#w7")

    # standOff comes after text
    assert result.index('<text') < result.index('<standOff')


def test_include_header():
    """include_header=True prepends the full teiHeader; absent by default."""
    doc = Document(f"{local_dir}/tei_with_standoff.xml")
    without = tostring(doc.get_passage("1"), encoding=str)
    assert '<teiHeader' not in without

    with_header = tostring(doc.get_passage("1", include_header=True), encoding=str)
    assert '<teiHeader' in with_header
    assert with_header.index('<teiHeader') < with_header.index('<text')


def test_include_header_and_standoff():
    """When both flags are set the order is teiHeader → text → standOff."""
    doc = Document(f"{local_dir}/tei_with_standoff.xml")
    result = tostring(doc.get_passage("1", include_header=True, include_standoff=True), encoding=str)
    assert result.index('<teiHeader') < result.index('<text') < result.index('<standOff')


def test_standoff_no_standoff():
    """include_standoff=True on a document with no standOff raises no error."""
    doc = Document(f"{local_dir}/base_tei.xml")
    result = tostring(doc.get_passage("Luke 1:1", include_standoff=True), encoding=str)
    assert '<standOff' not in result


def test_section_milestones_inside_chapters():
    """Test milestones cited under a non-milestone, non-traversing parent (a chapter <div>):
    the same @n occurs in every chapter, so neither the passage nor its boundary may leak
    into the following chapters"""
    doc = Document(f"{local_dir}/div_section_milestones.xml")

    refs = doc.get_reffs()
    assert [(r.ref, [c.ref for c in r.children]) for r in refs] == [
        ("1", ["1.1", "1.2"]),
        ("2", ["2.1", "2.2"]),
    ]

    assert tostring(doc.get_passage("1.1"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="chapter" n="1"><p><milestone unit="section" n="1"/>One one.</p></div>\n'
        '      </body>\n'
        '  </text>\n'
        '</TEI>'
    )
    # Last section of a chapter stops at the end of its own chapter: neither at the end of
    # the document, nor at the next chapter's first section (chapter 2 opens with "Before.",
    # which belongs to no section and must not be picked up here)
    assert tostring(doc.get_passage("1.2"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="chapter" n="1"><p><milestone unit="section" n="2"/>One two.</p></div>\n'
        '      </body>\n'
        '  </text>\n'
        '</TEI>'
    )
    assert tostring(doc.get_passage("2.1"), encoding=str) == (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text>\n'
        '    <body>\n'
        '      <div type="chapter" n="2"><p><milestone unit="section" n="1"/>Two one.</p></div>\n'
        '    </body>\n'
        '  </text>\n'
        '</TEI>'
    )


def test_section_milestones_double_slash_match():
    """A child citeStructure written "//x" behaves like ".//x" """
    doc = Document(f"{local_dir}/div_section_milestones_double_slash.xml")
    assert _flat_refs(doc.get_reffs()) == ["1", "1.1", "1.2", "2", "2.1", "2.2"]
    reference = Document(f"{local_dir}/div_section_milestones.xml")
    for ref in ["1", "1.1", "1.2", "2.1", "2.2"]:
        assert tostring(doc.get_passage(ref), encoding=str) == \
            tostring(reference.get_passage(ref), encoding=str)


def test_empty_citation_value_is_reported():
    """An unusable (empty) citation value points at the offending unit instead of failing
    later on with an unrelated message"""
    doc = Document(f"{local_dir}/div_section_milestones_empty_n.xml")
    with pytest.raises(ValueError, match="Empty citation value for unit 'chapter'"):
        doc.get_reffs()


_NS = 'xmlns="http://www.tei-c.org/ns/1.0"'


def _body(content: str) -> str:
    return f'<TEI {_NS}><text><body>{content}</body></text></TEI>'


def test_self_closing_leaf_uneven_depth():
    """A self-closing leaf unit (<lb/>) ends at the next <lb/> in document order, whatever its depth"""
    doc = Document(f"{local_dir}/cb_lb_self_closing_leaf.xml")
    assert [(r.ref, [c.ref for c in r.children]) for r in doc.get_reffs()] == [
        ("1", ["1.1", "1.2"]), ("2", ["2.1", "2.2"])
    ]
    expected = {
        "1.1": _body('<cb n="1"/><lb n="1"/>x'),
        "1.2": _body('<cb n="1"/><lb n="2"/>y'),
        "2.1": _body('<cb n="2"/><div><lb n="1"/><p>abc</p></div>'),
        "2.2": _body('<cb n="2"/><div><p><lb n="2"/>def</p></div>'),
    }
    for ref, xml in expected.items():
        assert tostring(doc.get_passage(ref), encoding=str) == xml, ref
    # Range: start anchors are copied, the second column's <cb/> is plain content of the range
    assert tostring(doc.get_passage("1.2", "2.1"), encoding=str) == _body(
        '<cb n="1"/><lb n="2"/>y<cb n="2"/><div><lb n="1"/><p>abc</p></div>'
    )


def test_self_closing_leaf_without_milestone_parent():
    doc = Document(f"{local_dir}/lb_self_closing_leaf.xml")
    assert tostring(doc.get_passage("1"), encoding=str) == _body('<div><lb n="1"/><p>abc</p></div>')
    assert tostring(doc.get_passage("2"), encoding=str) == _body('<div><p><lb n="2"/>def</p></div>')
    assert tostring(doc.get_passage("1", "2"), encoding=str) == _body('<div><lb n="1"/><p>abc<lb n="2"/>def</p></div>')
