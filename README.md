# pronext-mcp-tiaportal

Servidor MCP local por stdio para engenharia offline com Siemens TIA Portal V20. Abra um inventário de hardware e software pelo arquivo `.ap20`, escolha um bloco PLC nominalmente e exporte sua definição Siemens em XML. As tabelas de tags já exportadas também podem ser consultadas em JSON ou CSV.

## Instalação

Requisitos para projetos nativos: Windows de 64 bits, TIA Portal V20 com os produtos usados pelo projeto e Openness V20. O usuário da sessão Windows deve pertencer ao grupo **Siemens TIA Openness**. A leitura de um XML de tags requer apenas Python e os pacotes abaixo. [Instalação do Openness](https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/basics/installation/installing-tia-portal-openness)

No diretório deste MCP, use Python 3.11 ou superior.

```powershell
python -m pip install -r requirements.txt
python server.py
```

`server.py` aguarda mensagens MCP por stdin. No cliente, configure o servidor com o nome **pronext-mcp-tiaportal**, o caminho absoluto do Python como `command` e o caminho absoluto de `server.py` como único argumento. Use até 270 segundos para chamadas de projeto, pois o TIA inicia em um processo separado. Se o software estiver instalado em outro diretório, defina `PRONEXT_TIA_V20` com o caminho da pasta `Portal V20`.

## Uso na aula

| Ferramenta | Exemplo de pedido |
| --- | --- |
| `tia_environment` | “Confira a instalação do Portal e da DLL de engenharia V20.” |
| `tia_sessions` | “Liste os processos reconhecidos pelo Openness.” |
| `tia_project_inventory` | “Leia este arquivo .ap20 e mostre os dispositivos, os blocos por PLC e as tabelas de tags.” |
| `tia_export_block` | “Exporte o bloco Main do PLC do inventário para este novo arquivo XML.” |
| `tia_tag_export` | “Leia esta tabela XML de tags e devolva a primeira página em CSV.” |

Para o inventário e a exportação, forneça um projeto V20 desarquivado, com o arquivo `.ap20` e suas subpastas originais. O inventário abre o projeto em modo **Secondary**. Para a exportação, o TIA V20 exige modo **Primary**. O MCP copia o diretório completo para uma pasta temporária e abre a cópia em uma instância própria. Use uma versão salva e estável do projeto e reserve espaço temporário equivalente ao tamanho de sua pasta. O inventário devolve os nomes exatos para `device`, `plc`, `block` e a lista ordenada `groups` (lista vazia na raiz). Na exportação, `destination` deve apontar para um XML novo em diretório existente. O arquivo final aparece após o retorno bem-sucedido do método de exportação Siemens. O inventário inclui consistência e proteção de know-how dos blocos. As permissões do projeto continuam vigentes na cópia. [Abertura de projetos](https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/tia-portal-openness-api/functions-for-projects-and-project-data/opening-a-project)

Se o TIA mostrar **Openness access** durante uma chamada de projeto, confira se o processo solicitante é o Windows PowerShell que iniciou `openness.ps1`. O botão **Yes** autoriza aquela sessão. A aplicação pode apresentar a pergunta novamente ao iniciar outra operação. [Firewall do Openness](https://docs.tia.siemens.cloud/r/en-us/v20/tia-portal-openness-api-for-automation-of-engineering-workflows/tia-portal-openness-api/general-functions/tia-portal-openness-firewall)

## Pesquisa no GitHub

Foram consultados os repositórios, READMEs, árvores de código e metadados de licença. As referências estão fixadas nos commits avaliados. O servidor e o worker foram escritos para esta entrega.

| Referência | Recurso observado | Decisão para a PRONEXT |
| --- | --- | --- |
| [heilingbrunner/tiaportal-mcp · MIT](https://github.com/heilingbrunner/tiaportal-mcp/blob/7ce669d79bd4c13b112a187876fbb1190de537a3/src/TiaMcpServer/ModelContextProtocol/McpServer.Tags.cs) | Inventário de engenharia e acesso por ferramenta a tabelas, tags e constantes. O projeto também expõe blocos e grupos em seu catálogo. | Preservar no inventário o PLC e a hierarquia de grupos. Usar esses campos para identificar o bloco a exportar. |
| [Czarnak/tia-portal-mcp · MIT](https://github.com/Czarnak/tia-portal-mcp/tree/3d9d201e973b80ac6864898f87aaf6f6f4d8099f) | Separa transporte MCP do processo do Openness. Seu contrato de diagnóstico leva PID e caminho do projeto. A versão consultada é dirigida ao V21. | Executar a API V20 em um processo Windows PowerShell/.NET Framework e disponibilizar enumeração de sessões independente do inventário. |
| [rickgaiser/TiaMcp · AGPL-3.0](https://github.com/rickgaiser/TiaMcp/blob/fff5d879eb340ab8aaa632a42f6827a07b1304c3/src/TiaMcp.Formats/TagTableCsv.cs) | Representa uma tag por linha de CSV e expõe nome, tipo e endereço entre as colunas. | Acrescentar CSV paginado para conferência das exportações XML, com a tabela de origem em cada linha. |

## Testes

```powershell
python test_stdio.py
python test_stdio.py "C:\Ensaios\Projeto\Projeto.ap20"
```

O primeiro comando inicia um cliente e um servidor reais via stdio, enumera ferramentas e sessões, valida a leitura de XML de exemplo em JSON e CSV, a paginação e o erro para extensão de projeto incorreta. O segundo acrescenta a abertura de projeto, a leitura dos dispositivos e a exportação de um OB, FC ou FB para uma pasta temporária. O teste compara o nome do bloco no XML nativo ao nome retornado no inventário.

Em 27/11/2026, o cliente stdio encontrou as cinco ferramentas. Na cópia do projeto **Pronext aula 02**, o Openness V20 retornou **PLC01_Station**, **RIO01_Station** e **IHM01**. O ensaio exportou **FB_Transporte** em um XML de **50.725 bytes** e confirmou o nome do bloco lendo o atributo Siemens em `SW.Blocks.FB/AttributeList/Name`.
