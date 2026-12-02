from dapytains.tei.citeStructure import CiteStructureParser
from dapytains.processor import get_processor, get_xpath_proc
import os.path
import pytest

local_dir = os.path.join(os.path.dirname(__file__), "tei")


def test_parsing():
    xml_string = """<TEI xmlns="http://www.tei-c.org/ns/1.0">
    <teiHeader>
        <encodingDesc>
            <refsDecl>
                <citeStructure unit="book" match="//body/div" use="@n">
                    <citeStructure unit="chapter" match="div" use="position()" delim=" ">
                        <citeStructure unit="verse" match="div" use="position()" delim=":"/>
                        <citeStructure unit="bloup" match="l" use="position()" delim="#"/>
                    </citeStructure>
                </citeStructure>
            </refsDecl>
        </encodingDesc>
    </teiHeader>
    <text>
    <body>
    <div n="Luke">
        <div>
            <div>Text</div>
            <div>Text 2</div>
            <l>Text 3</l>
        </div>
    </div>
    <div n="Mark">
        <div>
            <div>Text A</div>
            <div>Text B</div>
            <l>Text C</l>
            <div>Text D</div>
        </div>
    </div>
    </body>
    </text>
    </TEI>
    """
    processor = get_processor()
    TEI = processor.parse_xml(xml_text=xml_string)
    xpath = get_xpath_proc(elem=TEI, processor=processor)
    citeStructure = xpath.evaluate_single("/TEI/teiHeader/encodingDesc/refsDecl[1]")
    parser = CiteStructureParser(citeStructure, processor=processor)

    # Generate XPath for "Luke 1:2"
    assert parser.generate_xpath("Luke 1:2") == "//body/div[@n='Luke']/div[position()=1]/div[position()=2]"

    # Generate XPath for "Luke 1#3"
    assert parser.generate_xpath("Luke 1#3") == "//body/div[@n='Luke']/div[position()=1]/l[position()=3]"

    # Generate XPath for "Luke 1" (partial match)
    assert parser.generate_xpath("Luke 1") == "//body/div[@n='Luke']/div[position()=1]"

    # Generate XPath for "Luke 1" (partial match)
    assert parser.generate_xpath("Luke") == "//body/div[@n='Luke']"

    assert [root.json() for root in parser.find_refs(root=TEI, structure=parser.structure)] == [
        {'citeType': 'book', 'identifier': 'Luke', 'parent': None, 'level': 1, 'members': [
            {'citeType': 'chapter', 'identifier': 'Luke 1', 'parent': 'Luke', 'level': 2,  'members': [
                {'citeType': 'verse', 'identifier': 'Luke 1:1', 'parent': 'Luke 1', 'level': 3},
                {'citeType': 'verse', 'identifier': 'Luke 1:2', 'parent': 'Luke 1', 'level': 3},
                {'citeType': 'bloup', 'identifier': 'Luke 1#1', 'parent': 'Luke 1', 'level': 3}
            ]
            }
        ]},
        {'citeType': 'book', 'identifier': 'Mark', 'parent': None, 'level': 1, 'members': [
            {'citeType': 'chapter', 'identifier': 'Mark 1', 'parent': 'Mark', 'level': 2, 'members': [
                {'citeType': 'verse', 'identifier': 'Mark 1:1', 'parent': 'Mark 1', 'level': 3},
                {'citeType': 'verse', 'identifier': 'Mark 1:2', 'parent': 'Mark 1', 'level': 3},
                {'citeType': 'bloup', 'identifier': 'Mark 1#1', 'parent': 'Mark 1', 'level': 3},
                {'citeType': 'verse', 'identifier': 'Mark 1:3', 'parent': 'Mark 1', 'level': 3}
            ]}
        ]}
    ]


def test_cite_data():
    processor = get_processor()
    TEI = processor.parse_xml(xml_file_name=f"{local_dir}/test_citeData.xml")
    xpath = get_xpath_proc(elem=TEI, processor=processor)
    citeStructure = xpath.evaluate_single("/TEI/teiHeader/encodingDesc/refsDecl[1]")
    parser = CiteStructureParser(citeStructure, processor=processor)
    refs = parser.find_refs(root=TEI, structure=parser.structure)
    refs = [ref.json() for ref in refs]
    assert refs == [
        {'citeType': 'book', 'identifier': '1', 'parent': None, 'level': 1, 'dublinCore': {
            'http://purl.org/dc/terms/title': ['Introduction', 'Introduction'],
            'http://purl.org/dc/terms/creator': ['John Doe']}},
        {'citeType': 'book', 'identifier': '2', 'parent': None, 'level': 1,
            'dublinCore': {'http://purl.org/dc/terms/title': ["Background", 'Contexte']}},
        {'citeType': 'book', 'identifier': '3', 'parent': None, 'level': 1, 'dublinCore': {
            'http://purl.org/dc/terms/title': ['Methodology', 'Méthodologie'],
            'http://purl.org/dc/terms/creator': ['Albert Einstein']}},
        {'citeType': 'book', 'identifier': '4', 'parent': None, 'level': 1, 'dublinCore': {
            'http://purl.org/dc/terms/title': ['Results', 'Résultats'],
            'http://purl.org/dc/terms/creator': ['Isaac Newton']}},
        {'citeType': 'book', 'identifier': '5', 'parent': None, 'level': 1, 'dublinCore': {
            'http://purl.org/dc/terms/title': ['Conclusion', 'Conclusion'],
            'http://purl.org/dc/terms/creator': ['Marie Curie']
        }}]


def test_advanced_cite_data():
    processor = get_processor()
    TEI = processor.parse_xml(xml_file_name=f"{local_dir}/test_citeData_two_levels.xml")
    xpath = get_xpath_proc(elem=TEI, processor=processor)
    citeStructure = xpath.evaluate_single("/TEI/teiHeader/encodingDesc/refsDecl[1]")
    parser = CiteStructureParser(citeStructure, processor=processor)
    refs = parser.find_refs(root=TEI, structure=parser.structure)
    refs = [ref.json() for ref in refs]
    assert refs == [
        {'citeType': 'part', 'identifier': 'part-1', 'parent': None, 'level': 1, 'members': [
            {'citeType': 'book', 'identifier': 'part-1.1', 'parent': 'part-1', 'level': 2, 'dublinCore': {
                'http://purl.org/dc/terms/title': ['Introduction', 'Introduction'],
                'http://purl.org/dc/terms/creator': ['John Doe']}},
            {'citeType': 'book', 'identifier': 'part-1.2', 'parent': 'part-1', 'level': 2, 'dublinCore': {
                'http://purl.org/dc/terms/title': ["Background", 'Contexte']
            }}
        ], 'extension': {"http://foo.bar/part": ["1"]}},
        {'citeType': 'part', 'identifier': 'part-2', 'parent': None, 'level': 1, 'members': [
            {'citeType': 'book', 'identifier': 'part-2.3', 'parent': 'part-2', 'level': 2, 'dublinCore': {
                'http://purl.org/dc/terms/title': ['Methodology', 'Méthodologie'],
                'http://purl.org/dc/terms/creator': ['Albert Einstein']}},
            {'citeType': 'book', 'identifier': 'part-2.4', 'parent': 'part-2', 'level': 2, 'dublinCore': {
                'http://purl.org/dc/terms/title': ['Results', 'Résultats'],
                'http://purl.org/dc/terms/creator': ['Isaac Newton']}}
        ], 'extension': {"http://foo.bar/part": ["2"]}},
        {'citeType': 'part', 'identifier': 'part-3', 'parent': None, 'level': 1, 'members': [
            {'citeType': 'book', 'identifier': 'part-3.5', 'parent': 'part-3', 'level': 2, 'dublinCore': {
                'http://purl.org/dc/terms/title': ['Conclusion', 'Conclusion'],
                'http://purl.org/dc/terms/creator': ['Marie Curie']
            }}
        ], 'extension': {"http://foo.bar/part": ["3"]}}]


def _parse_refs(match_parent, with_child=True):
    child = '<citeStructure unit="line" match="dap:self-closing(lb)" use="@n" delim="."/>' if with_child else ""
    xml = f"""<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><encodingDesc><refsDecl>
        <citeStructure unit="column" match="{match_parent}" use="@n">{child}</citeStructure>
    </refsDecl></encodingDesc></teiHeader><text><body><ab><cb n="1"/><lb n="1"/></ab></body></text></TEI>"""
    processor = get_processor()
    doc = processor.parse_xml(xml_text=xml)
    refs = get_xpath_proc(doc, processor=processor).evaluate_single("//refsDecl")
    return CiteStructureParser(refs, processor=processor)


def test_self_closing_marker():
    parser = _parse_refs("//body//dap:self-closing(cb[@n])")
    assert parser.structure.milestone is True
    assert parser.structure.match == "//body//cb[@n]"


@pytest.mark.parametrize("match", ["//body//cb", ".//lb", "//body//tei:pb[@n]", "//milestone", "/TEI/text/body//lb"])
def test_milestone_element_requires_marker(match):
    with pytest.raises(ValueError, match="dap:self-closing"):
        _parse_refs(match)


def test_non_milestone_element_needs_no_marker():
    assert _parse_refs("//body//div", with_child=True).structure.milestone is False


def test_self_closing_marker_nested_parentheses():
    parser = _parse_refs("//body//dap:self-closing(cb[starts-with(@n, '1)')])")
    assert parser.structure.milestone is True
    assert parser.structure.match == "//body//cb[starts-with(@n, '1)')]"


def test_self_closing_marker_errors():
    with pytest.raises(ValueError):
        _parse_refs("//body//dap:self-closing(cb", with_child=True)
    with pytest.raises(ValueError):
        _parse_refs("//body//dap:self-closing()")
    with pytest.raises(ValueError):
        _parse_refs("//body//dap:self-closing(cb)//dap:self-closing(lb)")


def test_self_closing_marker_on_leaf_unit():
    parser = _parse_refs("//body//dap:self-closing(cb)", with_child=False)
    assert parser.structure.milestone is True
    assert parser.structure.match == "//body//cb"


def test_milestone_child_match_is_normalised():
    # Children of a milestone are siblings: a bare step means `.//step`; explicit forms are untouched.
    assert _parse_refs("//body//dap:self-closing(cb)").structure.children[0].match == ".//lb"
    bare = '<citeStructure unit="line" match="dap:self-closing(lb)" use="@n" delim="."/>'

    def xml(m): return f'''<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><encodingDesc><refsDecl>
        <citeStructure unit="page" match="//body//dap:self-closing(pb)" use="@n">
          <citeStructure unit="column" match="{m}" use="@n" delim=".">{bare}</citeStructure>
        </citeStructure></refsDecl></encodingDesc></teiHeader><text><body/></text></TEI>'''
    processor = get_processor()
    for given, expected in [("dap:self-closing(cb)", ".//cb"), (".//dap:self-closing(cb)", ".//cb"),
                            ("dap:self-closing(cb[@n])", ".//cb[@n]"), ("following::dap:self-closing(cb)", "following::cb")]:
        doc = processor.parse_xml(xml_text=xml(given))
        refs = get_xpath_proc(doc, processor=processor).evaluate_single("//refsDecl")
        column = CiteStructureParser(refs, processor=processor).structure.children[0]
        assert column.match == expected
