"""MCP PRONEXT para engenharia offline com TIA Portal V20."""

import csv
import io
import json
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Annotated, Literal

from defusedxml import ElementTree
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

mcp = MCPServer("pronext-mcp-tiaportal", version="1.0.0")
Limit = Annotated[int, Field(ge=1, le=1000)]
Offset = Annotated[int, Field(ge=0)]


def portal_directory() -> Path:
    default = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Siemens/Automation/Portal V20"
    return Path(os.environ.get("PRONEXT_TIA_V20", str(default)))


def api_dll() -> Path:
    return portal_directory() / "PublicAPI/V20/Siemens.Engineering.dll"


def worker(action: str, path: Path | None = None, **options) -> dict:
    if not api_dll().is_file():
        raise ToolError("Instale o TIA Portal V20 com Openness ou configure PRONEXT_TIA_V20.")
    windows = Path(os.environ["SystemRoot"])
    shell = windows / "System32/WindowsPowerShell/v1.0/powershell.exe"
    args = [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive",
            "-File", str(Path(__file__).with_name("openness.ps1")), action]
    payload = {"dll": str(api_dll()), "path": str(path) if path else None, **options}
    try:
        result = subprocess.run(args, input=json.dumps(payload), capture_output=True,
                                encoding="utf-8", errors="replace", timeout=240,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise ToolError("Openness excedeu 240 s. Verifique avisos do TIA e permissões do usuário.") from exc
    if result.returncode:
        raise ToolError(result.stderr.strip() or "Falha no processo Openness.")
    return json.loads(result.stdout)


@mcp.tool()
def tia_environment() -> dict:
    """Verifica no disco o executável e a API V20 necessários para trabalhar com um projeto."""
    exe = portal_directory() / "Bin/Siemens.Automation.Portal.exe"
    return {"version": "V20", "exe": str(exe), "exe_present": exe.is_file(),
            "openness_dll": str(api_dll()), "api_present": api_dll().is_file()}


@mcp.tool()
def tia_sessions() -> dict:
    """Consulta o Openness e enumera as instâncias do TIA Portal, com PID, modo e projeto."""
    return worker("sessions")


def project_file(path: str) -> Path:
    file = Path(path).resolve(strict=True)
    if file.suffix.lower() != ".ap20" or not file.is_file():
        raise ToolError("Informe o arquivo .ap20 de um projeto V20 desarquivado.")
    return file


@mcp.tool()
def tia_project_inventory(path: str) -> dict:
    """Abre um .ap20 local em modo secundário e lista equipamentos, blocos e tabelas em grupos."""
    return worker("project", project_file(path))


@mcp.tool()
def tia_export_block(path: str, device: str, plc: str, groups: list[str], block: str,
                     destination: str) -> dict:
    """Exporta um bloco para um XML novo. Use device, plc, groups e block do inventário."""
    source = project_file(path)
    output = Path(destination).resolve()
    if output.suffix.lower() != ".xml" or not output.parent.is_dir() or output.exists():
        raise ToolError("Escolha um novo arquivo .xml em uma pasta existente.")
    if not (source.parent / "System").is_dir():
        raise ToolError("A pasta do projeto precisa conter a subpasta System do TIA.")
    if Path(tempfile.gettempdir()).resolve().is_relative_to(source.parent):
        raise ToolError("Coloque o projeto em uma pasta própria, fora da raiz de temporários.")

    def check_links(directory, names):
        for name in names:
            entry = Path(directory, name)
            if entry.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ToolError(f"A cópia isolada requer arquivos locais. Verifique o vínculo {entry}.")
        return []

    with tempfile.TemporaryDirectory(prefix="pronext-tia-copia-") as copy_root:
        # O método Export do Openness V20 exige um projeto primário.
        # Conclua a cópia antes de criar a área de saída, que pode estar dentro da origem.
        clone = Path(copy_root, "Projeto")
        shutil.copytree(source.parent, clone, ignore=check_links)
        return export_from_copy(clone / source.name, device, plc, groups, block, output)


def export_from_copy(source: Path, device: str, plc: str, groups: list[str], block: str, output: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="pronext-tia-", dir=output.parent) as temporary:
        target = Path(temporary, "bloco.xml")
        worker("block", source, device=device, plc=plc, groups=groups, block=block, target=str(target))
        if not target.stat().st_size:
            raise ToolError("O TIA retornou um arquivo vazio.")
        # No Windows, rename não sobrescreve um destino criado simultaneamente.
        target.rename(output)
    return {"block": block, "path": str(output), "bytes": output.stat().st_size}


def local_name(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def tags_from_export(path: str) -> list[dict]:
    file = Path(path).resolve(strict=True)
    if file.suffix.lower() != ".xml" or file.stat().st_size > 32 * 1024 * 1024:
        raise ToolError("Informe uma tabela XML exportada pelo TIA de até 32 MiB.")
    root = ElementTree.parse(file, forbid_dtd=True).getroot()
    tables = [node for node in root.iter() if local_name(node.tag) == "SW.Tags.PlcTagTable"]
    if not tables:
        raise ToolError("O XML não contém uma tabela SW.Tags.PlcTagTable.")

    def attributes(node):
        values = next((child for child in node if local_name(child.tag) == "AttributeList"), ())
        return {local_name(child.tag): child.text or "" for child in values}

    rows = []
    for table in tables:
        name = attributes(table).get("Name", "")
        for node in table.iter():
            if local_name(node.tag) == "SW.Tags.PlcTag":
                fields = attributes(node)
                rows.append({"table": name, "name": fields.get("Name"), "type": fields.get("DataTypeName"),
                             "address": fields.get("LogicalAddress")})
    return rows


@mcp.tool()
def tia_tag_export(path: str, format: Literal["json", "csv"] = "json",
                   offset: Offset = 0, limit: Limit = 200) -> dict:
    """Lê um XML de tags exportado e devolve uma página de tags em JSON ou em CSV com cabeçalho."""
    rows = tags_from_export(path)
    page = rows[offset:offset + limit]
    result = {"total": len(rows), "offset": offset, "returned": len(page)}
    if format == "json":
        return {**result, "tags": page}
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=("table", "name", "type", "address"))
    writer.writeheader()
    writer.writerows(page)
    return {**result, "csv": stream.getvalue()}


if __name__ == "__main__":
    mcp.run(transport="stdio")
