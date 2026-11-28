"""Teste do processo MCP. O argumento opcional ativa o ensaio com um projeto V20."""

import asyncio
import csv
import io
import json
import sys
import tempfile
from pathlib import Path

from defusedxml import ElementTree
from mcp import Client, StdioServerParameters


async def main(project: str | None) -> None:
    server = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).with_name("server.py"))])
    async with Client(server, read_timeout_seconds=270) as client:
        async def call(name, **args):
            result = await client.call_tool(name, args)
            assert not result.is_error, result.content
            return json.loads(result.content[0].text)

        listing = await client.list_tools()
        assert {tool.name for tool in listing.tools} == {
            "tia_environment", "tia_sessions", "tia_project_inventory", "tia_tag_export", "tia_export_block"
        }
        print("tools/list:", len(listing.tools))
        print("ambiente:", await call("tia_environment"))
        print("sessoes:", await call("tia_sessions"))
        with tempfile.TemporaryDirectory() as temp:
            xml = Path(temp, "tags.xml")
            xml.write_text("""<Document><SW.Tags.PlcTagTable><AttributeList><Name>Entradas</Name>
                </AttributeList><ObjectList><SW.Tags.PlcTag><AttributeList><Name>Sensor, 1</Name>
                <DataTypeName>Bool</DataTypeName><LogicalAddress>%I0.0</LogicalAddress>
                </AttributeList></SW.Tags.PlcTag></ObjectList></SW.Tags.PlcTagTable></Document>""")
            tags = await call("tia_tag_export", path=str(xml))
            assert tags["tags"] == [{"table": "Entradas", "name": "Sensor, 1", "type": "Bool", "address": "%I0.0"}]
            exported = await call("tia_tag_export", path=str(xml), format="csv")
            assert list(csv.DictReader(io.StringIO(exported["csv"]))) == tags["tags"]
            assert (await call("tia_tag_export", path=str(xml), offset=1))["returned"] == 0
            assert (await client.call_tool("tia_project_inventory", {"path": str(xml)})).is_error
            print("tags JSON, CSV, paginacao e validacao de extensao: OK")
            if project:
                design = await call("tia_project_inventory", path=project)
                assert design["primary"] is False
                print("inventario:", design["name"], [d["name"] for d in design["devices"]], flush=True)
                for device in design["devices"]:
                    for plc in device["plc_software"]:
                        for block in plc["blocks"]:
                            if block["type"] not in {"OB", "FC", "FB"} or not block["consistent"] or block["know_how_protected"]:
                                continue
                            dest = Path(temp, "bloco.xml")
                            result = await call("tia_export_block", path=project, device=device["name"],
                                                plc=plc["name"], groups=block["groups"], block=block["name"],
                                                destination=str(dest))
                            root = ElementTree.parse(dest).getroot()
                            assert root.find(f".//SW.Blocks.{block['type']}/AttributeList/Name").text == block["name"]
                            print("exportacao XML:", block["name"], result["bytes"], "bytes")
                            return
                raise AssertionError("O ensaio de exportação exige projeto com OB, FC ou FB.")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else None))
