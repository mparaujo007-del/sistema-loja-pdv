# Loja Online | Etapa 1

Base de um e-commerce em FastAPI, SQLAlchemy 2 e SQLite. O projeto cria sete tabelas de negócio vazias e a tabela técnica de versão do Alembic. Não há conta, senha ou produto de demonstração.

## Instalação no Windows

Use Python 3.11 ou superior com SQLite 3.35 ou superior. O serviço de pedidos usa o recurso SQL RETURNING. Extraia o ZIP e abra o PowerShell dentro de `online_store`. Execute os comandos um de cada vez.

```powershell
Set-Location backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Se o comando `py` estiver indisponível, use `python -m venv .venv` com a versão indicada. Não é preciso ativar o ambiente virtual. Interrompa o servidor com Ctrl+C.

## Instalação no Linux ou macOS

A partir de `online_store`, com Python 3.11 ou superior instalado, use os comandos abaixo.

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m uvicorn app.main:app --reload
```

Abra [a documentação do FastAPI](http://127.0.0.1:8000/docs). A aplicação ainda não expõe rotas de negócio. As pastas da vitrine e do painel foram preparadas para receber HTML, Tailwind via CDN e JavaScript. Até existirem páginas de entrada, uma visita a /store/ ou /admin/ retorna 404.

## Estrutura

```text
online_store/
  .gitignore
  README.md
  backend/
    requirements.txt
    alembic.ini
    data/
    app/
      __init__.py
      database.py
      models.py
      main.py
      core/
        __init__.py
        security.py
      routes/
        __init__.py
      schemas/
        __init__.py
        users.py
      services/
        __init__.py
        orders.py
    migrations/
      env.py
      script.py.mako
      versions/
        0001_create_store_schema.py
        0002_persist_customer_carts.py
    tests/
      test_store.py
  frontend/
    store/
      css/
      js/
    admin/
      css/
      js/
  uploads/
    products/
```

Os arquivos vazios .gitkeep preservam as pastas de dados e arquivos estáticos. Apenas as pastas de front-end e de imagens ficam disponíveis como conteúdo estático. O arquivo SQLite permanece em backend/data/store.sqlite3. A variável de ambiente STORE_DB_PATH permite escolher outro arquivo. Caminhos relativos partem de backend.

## Onde cada decisão fica

| Componente | Responsabilidade |
| --- | --- |
| app/database.py | Configura o SQLite com chaves estrangeiras em cada conexão e cria uma sessão por requisição. |
| app/models.py | Define as tabelas, as relações, os índices e as restrições aplicadas pelo banco. |
| app/schemas/ | Valida os dados externos antes de chamar os serviços. O cadastro público rejeita campos extras, inclusive is_admin. |
| app/core/security.py | Implementa hash e verificação de senha com Argon2 e criação e leitura de tokens JWT com validade de 30 minutos. |
| app/services/orders.py | Confirma o carrinho e cancela pedidos pendentes em transações independentes. |
| app/routes/ | Receberá as rotas HTTP da vitrine e da administração. |
| migrations/ | Versiona as alterações do banco para aplicar a mesma estrutura em cada instalação. |

## Relações e regras de dados

- Um usuário pode ter vários endereços e vários pedidos. A chave estrangeira composta garante que o endereço pertença ao comprador. O pedido também guarda os dados de entrega em JSON, preservando a compra caso o endereço seja editado. Um endereço vinculado a pedidos não pode ser excluído diretamente.
- Cada categoria reúne vários produtos. O slug é único dentro de cada tabela. Um produto tem uma imagem principal opcional. O campo image_url pode receber um caminho como `/uploads/products/example.webp`. A imagem fica fora do banco.
- O carrinho de um usuário cadastrado contém uma linha por produto. A quantidade deve ser inteira e positiva. Adicionar ao carrinho ainda não reserva estoque.
- Cada pedido contém vários itens. Cada item referencia um produto e registra nome, quantidade e preço unitário no momento da compra. Prefira desativar produtos com histórico.
- Os valores são inteiros em centavos de real. R$ 19,95 correspondem a 1995. O preço promocional pode ficar vazio e deve ser menor que o preço normal quando informado. O banco calcula o valor de cada linha e o total com frete. O serviço soma as linhas e grava o subtotal.
- Datas de criação usam UTC. Os endereços desta versão seguem o padrão brasileiro, com CEP de oito dígitos e UF de duas letras maiúsculas.

| Valor de status | Significado |
| --- | --- |
| pending | Pendente de pagamento, com estoque reservado |
| paid | Pago |
| shipped | Enviado |
| delivered | Entregue |
| cancelled | Cancelado |

Os meios previstos são PIX, crédito, débito e boleto. O campo registra o método escolhido. Ainda não existe integração com um provedor de pagamentos.

## Como o estoque é protegido

A confirmação deve usar uma sessão nova, sem transação iniciada. A futura rota deve obter o identificador do usuário autenticado e a cotação de frete do servidor. Os preços vêm do banco.

1. O serviço retira e lê os itens do carrinho em uma única operação dentro da transação.
2. Para cada item, a atualização exige produto ativo e saldo suficiente. A própria instrução SQL subtrai a quantidade.
3. Se uma atualização falhar, o serviço lança uma exceção. A transação restaura todo o carrinho e os saldos anteriores.
4. Se todas funcionarem, o serviço grava o pedido pendente e seus itens e confirma a transação. Cancelar um pedido pendente devolve o saldo uma única vez.

As rotas futuras devem usar esses serviços. Inserir um pedido diretamente via ORM não aciona a reserva. Uma confirmação de pagamento futura deve apenas atualizar o status, sem descontar o estoque novamente. A reserva permanece até o cancelamento ou prosseguimento do pedido. Expiração automática, estornos e atualizações de transporte ficam para outra etapa.

## Segurança e próximos módulos

Os testes usam bancos temporários e chaves aleatórias. Para usar as funções JWT em desenvolvimento, defina uma chave antes de iniciar o servidor. O comando abaixo gera uma chave local para a sessão atual do PowerShell.

```powershell
$env:JWT_SECRET = (& .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))")
```

Trocar a chave invalida tokens anteriores. Mantenha a chave fora do repositório. O token identifica o usuário. A autorização administrativa deve consultar is_admin no servidor a cada operação protegida. Arquivos estáticos do painel são públicos.

O cadastro, o login, os endpoints de upload, a validação de conteúdo das imagens, as telas, a cotação de frete e o processamento de pagamentos ainda precisam ser implementados. O serviço atual recebe o frete já calculado em centavos. O catálogo inicial usa uma imagem e um saldo por produto. Ainda não há variações por tamanho ou cor.

## Evolução do banco

Depois de mudar um modelo, crie uma revisão com `python -m alembic revision --autogenerate -m "Describe schema change"` no ambiente virtual. Revise o SQL gerado, faça backup dos dados existentes e execute `python -m alembic upgrade head`. Use `python -m alembic check` para conferir diferenças detectáveis entre os modelos e as migrações.
