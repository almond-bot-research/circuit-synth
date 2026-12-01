"""What `cs pcb fab` does to KiCad's IPC-2581 after the export (fab_export.clean_ipc2581).

KiCad 9 gives every name in the file from one list, so a part whose
designator is also a pin number of another part (C1 beside a connector with
a pin C1) is written as `C1_1`. The assembler reads the file by designator,
so the board's designators are put back wherever that leaves the names
unique. The BOM section is trimmed to sourcing data and its quantities count
the parts that are populated.

These run on XML written the way KiCad writes it; no pcbnew is needed.
"""

import re
import sys
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from circuit_synth.pcb import scripts

SCRIPTS = Path(scripts.__path__[0])
NS = "http://webstds.ipc.org/2581"


@pytest.fixture
def fab_export(monkeypatch):
    """fab_export as `cs pcb fab` imports it (scripts dir on sys.path), with
    a stand-in pcbnew: the XML functions need none."""
    monkeypatch.setitem(sys.modules, "pcbnew", types.SimpleNamespace(FromMM=lambda mm: round(mm * 1e6)))
    monkeypatch.syspath_prepend(str(SCRIPTS))
    for name in ("fab_export", "fab_rules", "design_rules", "kicadpcb"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    import fab_export as module

    return module


HEAD = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    f'<IPC-2581 revision="C" xmlns="{NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    'xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
    f'xsi:schemaLocation="{NS} http://webstds.ipc.org/2581/IPC-2581C.xsd">\n'
)

# The connector J1 was written first, so its pins C1 and C2 took those names
# and the capacitors C1 and C2 became C1_1 and C2_1. C10 was written before
# the connector's pin C10, so there it is the pin that was renamed.
BOARD = HEAD + """  <Content roleRef="Owner">
    <FunctionMode mode="ASSEMBLY"/>
    <StepRef name="demo"/>
  </Content>
  <Bom name="demo_1">
    <BomHeader revision="1.0" assembly="demo_2">
      <StepRef name="demo"/>
    </BomHeader>
    <BomItem OEMDesignNumberRef="Lib_CONN_CONN" quantity="1" pinCount="3" category="ELECTRICAL">
      <RefDes name="J1" packageRef="CONN" populate="true" layerRef="F.Cu"/>
      <Characteristics category="ELECTRICAL">
        <Textual definitionSource="KICAD" textualCharacteristicName="Author" textualCharacteristicValue="Antmicro"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="License" textualCharacteristicValue="Apache-2.0"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="MPN" textualCharacteristicValue="CONN-1"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="Manufacturer" textualCharacteristicValue="C&amp;K"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="Partnumber" textualCharacteristicValue="CONN 1"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="Value" textualCharacteristicValue="CONN"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="address" textualCharacteristicValue="io.conn"/>
      </Characteristics>
    </BomItem>
    <BomItem OEMDesignNumberRef="C0603_C0603_100nF ±10% 50V X7R" quantity="3" pinCount="2" category="ELECTRICAL">
      <RefDes name="C10" packageRef="C0603" populate="true" layerRef="F.Cu"/>
      <RefDes name="C2_1" packageRef="C0603" populate="false" layerRef="F.Cu"/>
      <RefDes name="C1_1" packageRef="C0603" populate="true" layerRef="F.Cu"/>
      <Characteristics category="ELECTRICAL">
        <Textual definitionSource="KICAD" textualCharacteristicName="DigiKey" textualCharacteristicValue="311-1344-1-ND"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="KiLib_Generator" textualCharacteristicValue="SMD_2terminal_chip_molded"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="LCSC" textualCharacteristicValue="C14663"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="LCSC Part" textualCharacteristicValue="C75547"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="Manufacturer" textualCharacteristicValue="YAGEO"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="Mouser" textualCharacteristicValue="603-CC603KRX7R9BB104"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="Partnumber" textualCharacteristicValue="CC0603KRX7R9BB104"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="Value" textualCharacteristicValue="100nF ±10% 50V X7R"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="address" textualCharacteristicValue="power.c_in"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="checksum" textualCharacteristicValue="5a33362771a768ff"/>
      </Characteristics>
    </BomItem>
    <BomItem OEMDesignNumberRef="C0603_C0603_1.5nF 50V X7R" quantity="1" pinCount="2" category="ELECTRICAL">
      <RefDes name="C328" packageRef="C0603" populate="false" layerRef="F.Cu"/>
      <Characteristics category="ELECTRICAL">
        <Textual definitionSource="KICAD" textualCharacteristicName="checksum" textualCharacteristicValue="5a33362771a768ff"/>
      </Characteristics>
    </BomItem>
  </Bom>
  <Ecad name="Design">
    <CadData>
      <Step name="demo">
        <Package name="CONN_1" type="OTHER">
          <Pin number="C1" electricalType="ELECTRICAL" type="THRU"/>
          <Pin number="C2" electricalType="ELECTRICAL" type="THRU"/>
          <Pin number="C10_1" electricalType="ELECTRICAL" type="THRU"/>
        </Package>
        <Package name="C0603_2" type="OTHER">
          <Pin number="1" electricalType="ELECTRICAL" type="SURFACE"/>
          <Pin number="2" electricalType="ELECTRICAL" type="SURFACE"/>
        </Package>
        <Component refDes="C10" packageRef="C0603_2" part="C0603_C0603_100nF ±10% 50V X7R" layerRef="F.Cu" mountType="SMT">
          <Location x="50.0" y="-50.0"/>
        </Component>
        <Component refDes="J1" packageRef="CONN_1" part="Lib_CONN_CONN" layerRef="F.Cu" mountType="THMT">
          <Location x="60.0" y="-60.0"/>
        </Component>
        <Component refDes="C1_1" packageRef="C0603_2" part="C0603_C0603_100nF ±10% 50V X7R" layerRef="F.Cu" mountType="SMT">
          <Xform rotation="180.0"/>
          <Location x="53.90" y="-62.20"/>
        </Component>
        <Component refDes="C2_1" packageRef="C0603_2" part="C0603_C0603_100nF ±10% 50V X7R" layerRef="F.Cu" mountType="SMT">
          <Location x="55.0" y="-50.0"/>
        </Component>
        <Component refDes="C328" packageRef="C0603_2" part="C0603_C0603_1.5nF 50V X7R" layerRef="F.Cu" mountType="SMT">
          <Location x="70.0" y="-70.0"/>
        </Component>
        <LogicalNet name="VIN">
          <PinRef componentRef="J1" pin="C1"/>
          <PinRef componentRef="C1_1" pin="1"/>
          <PinRef componentRef="C10" pin="1"/>
        </LogicalNet>
        <LogicalNet name="GND">
          <PinRef componentRef="J1" pin="C10_1"/>
          <PinRef componentRef="C2_1" pin="2"/>
        </LogicalNet>
        <LayerFeature layerRef="F.Cu">
          <Set net="VIN">
            <Pad padstackDefRef="PADSTACK_3">
              <Location x="53.20" y="-62.20"/>
              <StandardPrimitiveRef id="RECT_3"/>
              <PinRef componentRef="C1_1" pin="1"/>
            </Pad>
            <Pad padstackDefRef="PADSTACK_7">
              <Location x="58.0" y="-60.0"/>
              <StandardPrimitiveRef id="CIRCLE_1"/>
              <PinRef componentRef="J1" pin="C1"/>
            </Pad>
          </Set>
        </LayerFeature>
        <LayerFeature layerRef="F.Silkscreen">
          <Set geometryUsage="GRAPHIC" componentRef="C1_1">
            <Features>
              <Location x="0.0" y="0.0"/>
              <Line startX="52.510" startY="-62.60" endX="52.510" endY="-61.80">
                <LineDesc lineWidth="0.250" lineEnd="ROUND"/>
              </Line>
            </Features>
          </Set>
          <Set geometryUsage="TEXT" componentRef="C2_1">
            <NonstandardAttribute name="TEXT" value="C2" type="STRING"/>
          </Set>
          <Set geometryUsage="GRAPHIC" componentRef="J1">
            <Features>
              <Location x="0.0" y="0.0"/>
            </Features>
          </Set>
        </LayerFeature>
      </Step>
    </CadData>
  </Ecad>
</IPC-2581>
"""

DESIGNATORS = ["C10", "J1", "C1", "C2", "C328"]


def parse(text: str) -> ET.Element:
    return ET.fromstring(text)


def values(root: ET.Element, tag: str, attribute: str) -> list[str]:
    return [el.get(attribute) for el in root.iter(f"{{{NS}}}{tag}") if el.get(attribute) is not None]


def small(names: list[str]) -> ET.Element:
    """A file with one component per name, each in the BOM and on a net."""
    refdes = "".join(f'<RefDes name="{n}" packageRef="P" populate="true" layerRef="F.Cu"/>' for n in names)
    parts = "".join(f'<Component refDes="{n}" packageRef="P_1" part="X" layerRef="F.Cu" mountType="SMT"/>' for n in names)
    pins = "".join(f'<PinRef componentRef="{n}" pin="1"/>' for n in names)
    return parse(
        HEAD + f'<Bom name="b"><BomItem OEMDesignNumberRef="X" quantity="{len(names)}" pinCount="1" '
        f'category="ELECTRICAL">{refdes}<Characteristics category="ELECTRICAL"/></BomItem></Bom>'
        f'<Ecad name="Design"><CadData><Step name="s">{parts}<LogicalNet name="N">{pins}</LogicalNet>'
        "</Step></CadData></Ecad></IPC-2581>"
    )


# ----------------------------------------------------------- designators

def test_renamed_components_get_the_board_designator_everywhere(fab_export):
    root = parse(BOARD)
    renamed, missing = fab_export.restore_designators(root, DESIGNATORS)
    assert renamed == {"C1_1": "C1", "C2_1": "C2"}
    assert missing == []
    assert values(root, "Component", "refDes") == ["C10", "J1", "C1", "C2", "C328"]
    assert values(root, "RefDes", "name") == ["J1", "C10", "C2", "C1", "C328"]
    # nets and pads
    assert values(root, "PinRef", "componentRef") == ["J1", "C1", "C10", "J1", "C2", "C1", "J1"]
    # silkscreen and other graphics that belong to a part
    assert values(root, "Set", "componentRef") == ["C1", "C2", "J1"]
    names = [el.get(a) for el in root.iter() for a in ("refDes", "componentRef") if el.get(a)]
    assert not [name for name in names if name.endswith("_1")]


def test_pin_and_package_names_are_left_alone(fab_export):
    root = parse(BOARD)
    before = [values(root, tag, attribute) for tag, attribute in (
        ("Pin", "number"), ("PinRef", "pin"), ("Component", "packageRef"), ("Package", "name"),
        ("RefDes", "packageRef"), ("Component", "part"), ("LogicalNet", "name"),
    )]
    fab_export.restore_designators(root, DESIGNATORS)
    after = [values(root, tag, attribute) for tag, attribute in (
        ("Pin", "number"), ("PinRef", "pin"), ("Component", "packageRef"), ("Package", "name"),
        ("RefDes", "packageRef"), ("Component", "part"), ("LogicalNet", "name"),
    )]
    assert after == before
    # the connector's pins: C1 and C2 as on the part, C10 still as KiCad named it
    assert values(root, "Pin", "number")[:3] == ["C1", "C2", "C10_1"]
    assert ("J1", "C10_1") in [(el.get("componentRef"), el.get("pin")) for el in root.iter(f"{{{NS}}}PinRef")]
    assert values(root, "Package", "name") == ["CONN_1", "C0603_2"]


def test_a_designator_that_ends_in_a_number_suffix_is_kept(fab_export):
    root = small(["U1_1", "U1", "R2_3"])
    renamed, missing = fab_export.restore_designators(root, ["U1", "U1_1", "R2_3"])
    assert renamed == {} and missing == []
    assert values(root, "Component", "refDes") == ["U1_1", "U1", "R2_3"]


def test_two_parts_with_one_designator_keep_kicads_names(fab_export):
    # R1 twice on the board: KiCad wrote R1 and R1_1, and R1_1 cannot become R1
    root = small(["R1", "R1_1", "C5"])
    renamed, missing = fab_export.restore_designators(root, ["R1", "R1", "C5"])
    assert renamed == {}
    assert missing == ["R1"]
    assert values(root, "Component", "refDes") == ["R1", "R1_1", "C5"]

    # both renamed (a pin R1 came first): neither can take the one name
    root = small(["R1_1", "R1_2"])
    renamed, missing = fab_export.restore_designators(root, ["R1", "R1"])
    assert renamed == {}
    assert missing == ["R1", "R1"]
    assert values(root, "RefDes", "name") == ["R1_1", "R1_2"]


def test_a_name_that_is_another_parts_designator_is_not_taken(fab_export):
    # The board has C1 and C1_1, and a pin C1 came first: KiCad wrote C1 as
    # C1_1 and C1_1 as C1_1_1. C1_1_1 may not become C1_1 (taken), and the
    # file's C1_1 cannot be told from the board's, so nothing is renamed and
    # C1 is reported.
    root = small(["C1_1", "C1_1_1"])
    renamed, missing = fab_export.restore_designators(root, ["C1", "C1_1"])
    assert renamed == {}
    assert missing == ["C1"]
    assert values(root, "Component", "refDes") == ["C1_1", "C1_1_1"]

    # C1_1 was written before the pin, C1 after it: C1_2 is C1
    root = small(["C1_1", "C1_2"])
    renamed, missing = fab_export.restore_designators(root, ["C1_1", "C1"])
    assert renamed == {"C1_2": "C1"} and missing == []
    assert values(root, "PinRef", "componentRef") == ["C1_1", "C1"]


def test_names_that_are_no_designator_are_left_and_reported(fab_export):
    root = small(["X9_1", "R1"])
    renamed, missing = fab_export.restore_designators(root, ["R1", "R2"])
    assert renamed == {}
    assert missing == ["R2"]
    assert values(root, "Component", "refDes") == ["X9_1", "R1"]


def test_a_colon_stays_the_underscore_kicad_made_of_it(fab_export):
    # KiCad writes ':' as '_' in revision C, where a colon separates a prefix
    root = small(["A_1", "B_2_1"])
    renamed, missing = fab_export.restore_designators(root, ["A:1", "B:2"])
    assert renamed == {"B_2_1": "B_2"} and missing == []
    assert values(root, "Component", "refDes") == ["A_1", "B_2"]


def test_a_file_whose_names_are_right_is_not_changed(fab_export):
    root = small(["R1", "R2", "C1"])
    before = ET.tostring(root)
    assert fab_export.restore_designators(root, ["C1", "R2", "R1"]) == ({}, [])
    assert ET.tostring(root) == before


# ------------------------------------------------------------------- BOM

def characteristics(root: ET.Element) -> list[list[str]]:
    return [
        [t.get("textualCharacteristicName") for t in item.iter(f"{{{NS}}}Textual")]
        for item in root.iter(f"{{{NS}}}BomItem")
    ]


def test_only_sourcing_data_stays_in_the_bom_characteristics(fab_export):
    root = parse(BOARD)
    dropped = fab_export.filter_characteristics(root)
    assert dropped == ["Author", "KiLib_Generator", "LCSC Part", "License", "MPN", "address", "checksum"]
    assert characteristics(root) == [
        ["Manufacturer", "Partnumber", "Value"],
        ["DigiKey", "LCSC", "Manufacturer", "Mouser", "Partnumber", "Value"],
        [],
    ]
    kept = {
        t.get("textualCharacteristicName"): t.get("textualCharacteristicValue")
        for t in root.iter(f"{{{NS}}}Textual")
    }
    assert kept["Manufacturer"] == "YAGEO" and kept["Value"] == "100nF ±10% 50V X7R"
    assert kept["DigiKey"] == "311-1344-1-ND" and kept["Mouser"] == "603-CC603KRX7R9BB104"
    # an item left without any keeps its (empty) Characteristics element
    assert len(list(root.iter(f"{{{NS}}}Characteristics"))) == 3


def test_characteristic_names_are_compared_without_case(fab_export):
    root = parse(BOARD.replace('"DigiKey"', '"Digikey"').replace('"Author"', '"AUTHOR"'))
    assert "AUTHOR" in fab_export.filter_characteristics(root)
    assert "Digikey" in characteristics(root)[1]


def test_quantity_counts_the_populated_references(fab_export):
    root = parse(BOARD)
    assert values(root, "BomItem", "quantity") == ["1", "3", "1"]
    assert fab_export.count_populated(root) == 2
    assert values(root, "BomItem", "quantity") == ["1", "2", "0"]
    # the references themselves stay, with their flag
    assert values(root, "RefDes", "populate") == ["true", "true", "false", "true", "false"]
    assert fab_export.count_populated(root) == 0


# ------------------------------------------------------------- the file

def test_the_file_is_rewritten_as_the_same_document(fab_export, tmp_path, capsys):
    path = tmp_path / "demo.xml"
    path.write_text(BOARD, encoding="utf-8")
    warnings = fab_export.clean_ipc2581(path, DESIGNATORS)
    assert warnings == []
    out = capsys.readouterr().out
    assert "2 designator(s) restored" in out and "C1_1 -> C1" in out

    text = path.read_text(encoding="utf-8")
    assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<IPC-2581 ')
    assert text.endswith("</IPC-2581>\n")
    # still the IPC-2581 namespace as the default one, no invented prefixes
    assert f'xmlns="{NS}"' in text and "ns0:" not in text
    assert 'xsi:schemaLocation="' in text
    assert "100nF ±10% 50V X7R" in text and "C&amp;K" in text

    # Every line is a line kicad-cli wrote (the root element too, with its
    # attributes in kicad-cli's order and the namespace declaration nothing
    # uses), but for the lines that name a renamed part or carry a corrected
    # quantity, and a list of characteristics that has none left; the only
    # lines gone are the dropped characteristics.
    before, after = BOARD.splitlines(), text.splitlines()
    assert after[:2] == before[:2]
    changed = [line for line in after if line not in before]
    emptied = '      <Characteristics category="ELECTRICAL"/>'
    assert all(
        re.search(r'(refDes|componentRef|RefDes name)="C[12]"|quantity="[02]"', line)
        for line in changed
        if line != emptied
    ), changed
    assert changed.count(emptied) == 1
    gone = [line for line in before if line not in after]
    kept = ("C1_1", "C2_1", "<BomItem ")
    assert all("<Textual " in line or any(k in line for k in kept) for line in gone), gone
    # ... and the end tag of the one list that became an empty element
    assert len(after) == len(before) - sum(1 for line in gone if "<Textual " in line) - 1

    root = ET.parse(path).getroot()
    assert root.tag == f"{{{NS}}}IPC-2581" and root.get("revision") == "C"
    assert values(root, "Component", "refDes") == ["C10", "J1", "C1", "C2", "C328"]
    assert values(root, "BomItem", "quantity") == ["1", "2", "0"]
    assert "LCSC Part" not in text and "Author" not in text and "checksum" not in text

    # nothing else moved: the same elements in the same order, less the
    # dropped characteristics, with the same attributes but for the names
    old = [el for el in parse(BOARD).iter() if not el.tag.endswith("Textual")]
    new = [el for el in root.iter() if not el.tag.endswith("Textual")]
    assert [el.tag for el in new] == [el.tag for el in old]
    for a, b in zip(old, new):
        skip = {"refDes", "componentRef", "quantity"}
        if a.tag == f"{{{NS}}}RefDes":
            skip.add("name")
        assert {k: v for k, v in a.attrib.items() if k not in skip} == {
            k: v for k, v in b.attrib.items() if k not in skip
        }


def test_designators_that_cannot_be_restored_are_a_warning(fab_export, tmp_path):
    path = tmp_path / "demo.xml"
    path.write_text(BOARD, encoding="utf-8")
    warnings = fab_export.clean_ipc2581(path, DESIGNATORS + ["C1"])
    assert len(warnings) == 1
    assert "C1" in warnings[0] and "IPC-2581" in warnings[0]


NOTHING_TO_DO = HEAD + """  <Bom name="demo_1">
    <BomItem OEMDesignNumberRef="R0603_R0603_10kΩ ±1%" quantity="1" pinCount="2" category="ELECTRICAL">
      <RefDes name="R1" packageRef="R0603" populate="true" layerRef="F.Cu"/>
      <Characteristics category="ELECTRICAL">
        <Textual definitionSource="KICAD" textualCharacteristicName="Manufacturer" textualCharacteristicValue="C&amp;K &lt;a&gt; &quot;b&quot;"/>
        <Textual definitionSource="KICAD" textualCharacteristicName="Value" textualCharacteristicValue="10kΩ ±1%"/>
      </Characteristics>
    </BomItem>
  </Bom>
  <Ecad name="Design">
    <CadData>
      <Step name="demo">
        <Component refDes="R1" packageRef="R0603" part="R0603_R0603_10kΩ ±1%" layerRef="F.Cu" mountType="SMT">
          <Location x="50.0" y="-50.0"/>
          <NonstandardAttribute name="TEXT" value="USB&#xA;BENCH&#x9;ONLY&#xD; it's &amp;#10;" type="STRING"/>
        </Component>
      </Step>
    </CadData>
  </Ecad>
</IPC-2581>
"""


def test_a_file_with_nothing_to_change_stays_byte_for_byte(fab_export, tmp_path, capsys):
    path = tmp_path / "demo.xml"
    path.write_bytes(NOTHING_TO_DO.encode("utf-8"))
    assert fab_export.clean_ipc2581(path, ["R1"]) == []
    # ... also the line break, tab and carriage return in a text on the
    # board, which kicad-cli writes as &#xA; &#x9; &#xD;
    assert path.read_bytes() == NOTHING_TO_DO.encode("utf-8")
    assert "IPC-2581" not in capsys.readouterr().out
    text = next(el for el in ET.parse(path).getroot().iter() if el.get("name") == "TEXT")
    assert text.get("value") == "USB\nBENCH\tONLY\r it's &#10;"


# Root elements the rewrite cannot copy from the input, because the names
# ElementTree writes in the rest of the file need other declarations: a
# namespace that is declared further down, a prefix for the file's own
# namespace. And ones it can: other quotes, a root that is one empty element.
OTHER_ROOTS = {
    "namespace declared on a child": (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<IPC-2581 revision="C" xmlns="{NS}">\n'
        '  <Bom name="b"><x:Note xmlns:x="urn:x" x:kind="a">text</x:Note></Bom>\n'
        '  <Component refDes="C1_1"/>\n</IPC-2581>\n'
    ),
    "prefix for the file's namespace": (
        f'<?xml version="1.0"?>\n<ipc:IPC-2581 revision="C" xmlns:ipc="{NS}" xmlns="{NS}">\n'
        '  <ipc:Component refDes="C1_1"/>\n  <Component refDes="R1"/>\n</ipc:IPC-2581>\n'
    ),
    "single quotes and a comment first": (
        f"<?xml version='1.0' encoding='UTF-8'?>\n<!-- <IPC-2581> by a tool -->\n"
        f"<IPC-2581 revision='C' note='a > b' xmlns='{NS}'>\n  <Component refDes='C1_1'/>\n</IPC-2581>\n"
    ),
    "no namespace": '<IPC-2581 revision="C">\n  <Component refDes="C1_1"/>\n</IPC-2581>\n',
    "an empty root": f'<IPC-2581 revision="C" xmlns="{NS}"></IPC-2581>\n',
    "an empty root, one tag": f'<IPC-2581 revision="C" xmlns="{NS}"/>\n',
}


@pytest.mark.parametrize("case", sorted(OTHER_ROOTS))
def test_the_rewritten_file_is_the_same_document_whatever_its_root_looks_like(fab_export, tmp_path, case):
    source = OTHER_ROOTS[case]
    path = tmp_path / "demo.xml"
    path.write_text(source, encoding="utf-8")
    fab_export.clean_ipc2581(path, ["C1", "R1"])
    text = path.read_text(encoding="utf-8")
    # the same document, prefixes aside, with the one name restored
    assert ET.canonicalize(text, rewrite_prefixes=True) == ET.canonicalize(
        source.replace("C1_1", "C1"), rewrite_prefixes=True
    )
    assert "C1_1" not in text


def test_the_root_element_is_copied_only_when_the_rest_of_the_file_fits_it(fab_export, tmp_path):
    def rewritten(source: str) -> str:
        path = tmp_path / "demo.xml"
        path.write_text(source, encoding="utf-8")
        fab_export.clean_ipc2581(path, ["C1", "R1"])
        return path.read_text(encoding="utf-8")

    def root_line(source: str) -> str:
        return next(line for line in source.splitlines() if line.startswith(("<IPC-2581", "<ipc:IPC-2581")))

    for case in ("single quotes and a comment first", "no namespace"):
        assert root_line(OTHER_ROOTS[case]) in rewritten(OTHER_ROOTS[case]), case
    for case in ("namespace declared on a child", "prefix for the file's namespace"):
        assert root_line(OTHER_ROOTS[case]) not in rewritten(OTHER_ROOTS[case]), case
