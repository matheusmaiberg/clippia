# profiles/

Registro de perfis do projeto: uma identidade (marca/conta) por arquivo
`<id>.yaml`, com os dados locais da máquina no `<id>.local.yaml` ao lado.

## Arquivos

| Arquivo | Versionado | Conteúdo |
|---|---|---|
| `<id>.yaml` | sim | `schema`, `id`, `name`, contas com identificador público (e-mail da marca, @handle, URL) |
| `<id>.local.yaml` | não (gitignored) | perfil do navegador (browse/Edge), sessões ativas, e-mail de recuperação pessoal, `item_id` do Bitwarden por serviço |

## Regras

- **Nunca** colocar senha, token, TOTP ou segredo em qualquer YAML desta
  pasta — nem no versionado, nem no local. O padrão do projeto é o de
  `settings/credentials.yaml` + `app/scraper/credentials.py`: o YAML guarda
  só o `item_id`; o valor mora no Bitwarden e só existe em memória.
- Dado pessoal (e-mail de recuperação pessoal, data de nascimento) não vai
  para o arquivo versionado; se precisar ficar registrado, vai no `.local.yaml`.
- `item_id` de serviço ainda não criado no vault fica
  `bitwarden_item_id: null` com `status: pending_vault_item`. Criar o item
  no Bitwarden, guardar a senha lá (não no YAML) e preencher o `item_id`.

## Novo perfil

1. Criar `profiles/<id>.yaml` a partir de `double-coverage.yaml`.
2. Parear o perfil de navegador dedicado (`browse pair`), logar as contas
   nele e preencher `profiles/<id>.local.yaml` com browser/profile ids.
3. Criar os itens no Bitwarden e preencher os `item_id` no `.local.yaml`.
