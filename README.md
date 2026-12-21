# Group Cloner

Aplicativo desktop para Windows que auxilia na migração e no backup de grupos e fóruns do Telegram. A interface está em português e utiliza uma conta de usuário via Telethon.

![Interface do Group Cloner](docs/interface.png)

## Recursos

- Configuração de API ID e API hash pela interface, com login por código e verificação em duas etapas.
- Pesquisa de grupos e canais acessíveis à conta e seleção de tópicos.
- Criação de supergrupo ou uso de destino existente, com revisão e confirmação.
- Filtros de mensagens, modos de cópia, álbuns, respostas e fixações.
- Simulação, progresso, pausa, cancelamento e checkpoint SQLite.
- Exportação opcional de membros, convite e sincronização enquanto o aplicativo estiver conectado.
- Temas claro e escuro, perfis locais e relatórios CSV.

## Requisitos

- Windows de 64 bits.
- Conta Telegram com acesso aos grupos e permissões necessárias.
- API ID e API hash obtidos em [my.telegram.org](https://my.telegram.org).
- Python 3.12 para executar pelo código ou compilar. O executável distribuído inclui o runtime.

## Instalação

### Executável

Quando houver uma versão publicada em **Releases**, baixe `GroupCloner.exe` e abra o arquivo. Confira a origem do download antes de executá-lo.

As releases incluem `SHA256SUMS.txt` para conferir o arquivo e `ThirdPartyLicenses.zip` com avisos de terceiros.

### Pelo código-fonte

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

Se a política do PowerShell impedir a ativação, execute diretamente `.\.venv\Scripts\python.exe main.py` após instalar as dependências com esse mesmo interpretador.

## Como usar

1. Em **Configurações**, informe suas credenciais de API e conecte a conta.
2. Em **Origem**, atualize o diretório e escolha o grupo ou canal autorizado.
3. Em **Destino**, crie um supergrupo ou selecione um existente.
4. Em **Opções**, escolha tópicos, tipos de mensagem e filtros.
5. Em **Revisão**, use **Simular** para contar os itens elegíveis. Confira a origem e o destino antes de confirmar a cópia.
6. Para retomar, selecione o mesmo par de grupos. Confira o relatório e o destino quando o servidor não confirmar um ID.

## Limites

O Telegram atribui novos IDs e datas. Visualizações, votos e reações de terceiros não são transferidos. A autoria depende do modo de cópia e das regras do servidor. Conteúdo protegido é recusado. Permissões, mídias expiradas e tipos não suportados podem impedir a cópia. A sincronização depende de o programa permanecer conectado e pode perder eventos enquanto estiver desligado.

O programa não adiciona membros automaticamente. Consulte os relatórios locais para identificar itens ignorados ou com erro. A integração com uma conta real precisa ser validada em um grupo de teste autorizado.

## Dados e privacidade

Os dados ficam em `%APPDATA%\GroupCloner`. O API hash é protegido pelo Windows DPAPI. A sessão do Telethon concede acesso à conta. Nunca publique arquivos `.session`, bancos de dados, perfis, logs ou relatórios de membros. A pasta pode ser aberta em **Preferências**.

## Uso responsável e responsabilidade

Use a ferramenta apenas com autorização e respeite a privacidade, os direitos de terceiros, os termos do Telegram e a legislação aplicável. Cada usuário é responsável pelas próprias ações e pelo conteúdo que decide copiar ou compartilhar.

Os autores e mantenedores não controlam o uso feito por terceiros. Na medida permitida pela legislação aplicável, não se responsabilizam por usos indevidos, danos ou consequências decorrentes do uso da ferramenta. O software é fornecido sem garantias, conforme a licença.

## Testes e compilação

```powershell
python -m pytest -q
.\build.bat
```

O script cria um ambiente virtual, executa os testes e gera `dist/GroupCloner.exe` e o pacote de licenças. Consulte [CONTRIBUTING.md](CONTRIBUTING.md) para contribuir e [SECURITY.md](SECURITY.md) para relatar vulnerabilidades.

## GitHub Actions e releases

O fluxo executa testes e compila no Windows em pull requests e pushes para `main`. Um push de tag com prefixo `v`, como `v1.0.0`, cria uma release com o executável, o checksum e os avisos de terceiros após o build passar. A automação requer permissão de escrita para a etapa de release.

Antes de publicar uma tag, revise as alterações e confirme a versão em `version.txt`. Os artefatos de cada build também ficam disponíveis na execução do workflow.

## Licença

Distribuído sob a [licença MIT](LICENSE). Telegram e suas marcas pertencem aos respectivos titulares. Este projeto é independente.
