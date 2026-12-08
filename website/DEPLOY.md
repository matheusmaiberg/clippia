# Deploy do Clippia Website no Cloudflare Pages

## Pré-requisitos

- Conta no Cloudflare
- Node.js 20+ e pnpm instalados
- Domínio `suevich.com` já configurado no Cloudflare (ou subdomínio)

---

## Opção 1: Deploy via Wrangler CLI (Recomendado)

### 1. Instalar Wrangler

```bash
pnpm add -g wrangler
# ou
npm install -g wrangler
```

### 2. Login no Cloudflare

```bash
wrangler login
# Abre o navegador para autorizar
```

### 3. Build do projeto

```bash
cd C:\Users\mathe\Videos\clipping\website
pnpm install
pnpm run build
```

> O comando `pnpm run build` gera a pasta `dist/` com:
> - `dist/index.html` (PT - raiz)
> - `dist/privacy/index.html` (PT)
> - `dist/terms/index.html` (PT)
> - `dist/en/index.html` (EN)
> - `dist/en/privacy/index.html` (EN)
> - `dist/en/terms/index.html` (EN)
> - Assets em `dist/assets/`

### 4. Deploy no Cloudflare Pages

```bash
# Primeira vez - cria o projeto
wrangler pages deploy dist --project-name=clippia

# Deploys subsequentes
wrangler pages deploy dist --project-name=clippia
```

### 5. Configurar domínio personalizado

Após o primeiro deploy, no dashboard do Cloudflare Pages:

1. Acesse **Workers & Pages** → **clippia** → **Custom domains**
2. Clique em **Add a custom domain**
3. Digite: `clippia.suevich.com`
4. O Cloudflare configurará os registros DNS automaticamente (já que `suevich.com` está na mesma conta)

> **Alternativa**: Se quiser em `suevich.com/clippia`, adicione `suevich.com` como domínio e configure um **Page Rule** ou **Redirect Rule** para servir o projeto em `/clippia/*`. Recomendo o subdomínio `clippia.suevich.com` — mais limpo para SEO e cookies.

---

## Opção 2: Deploy via Dashboard (Upload direto)

1. Faça o build local: `pnpm run build`
2. Compacte a pasta `dist/` em `.zip`
3. Acesse: https://dash.cloudflare.com → **Workers & Pages** → **Pages** → **Create a project** → **Upload assets**
4. Arraste o `.zip` ou selecione a pasta `dist/`
5. Nome do projeto: `clippia`
6. Configure o domínio personalizado como na Opção 1

---

## Opção 3: Deploy automático via Git (CI/CD)

### 1. Push para repositório Git

```bash
cd C:\Users\mathe\Videos\clipping\website
git init
git add .
git commit -m "Initial Clippia website"
git branch -M main
git remote add origin https://github.com/seu-usuario/clippia-website.git
git push -u origin main
```

### 2. Conectar no Cloudflare Pages

1. Dashboard → **Workers & Pages** → **Pages** → **Create a project** → **Connect to Git**
2. Selecione o repositório
3. Configurações de build:
   - **Framework preset**: Astro
   - **Build command**: `pnpm run build`
   - **Build output directory**: `dist`
   - **Root directory**: `website` (se o repo tiver outras pastas)
4. **Environment variables** (se precisar): nenhuma obrigatória
5. Clique em **Save and Deploy**

### 3. Domínio personalizado

Mesmo processo da Opção 1.

---

## Variáveis de ambiente necessárias

Nenhuma obrigatória para o site estático funcionar.

Opcional (se quiser analytics próprio):
```
PLAUSIBLE_DOMAIN=clippia.suevich.com
PLAUSIBLE_API_HOST=https://plausible.seu-dominio.com
```

---

## Verificação pós-deploy

### URLs esperadas (PT - padrão)

| Página | URL |
|--------|-----|
| Home | `https://clippia.suevich.com/` |
| Privacidade | `https://clippia.suevich.com/privacy/` |
| Termos | `https://clippia.suevich.com/terms/` |

### URLs esperadas (EN)

| Página | URL |
|--------|-----|
| Home | `https://clippia.suevich.com/en/` |
| Privacidade | `https://clippia.suevich.com/en/privacy/` |
| Termos | `https://clippia.suevich.com/en/terms/` |

### Checklist TikTok Login Kit

No **TikTok Developer Console** → **App Details**:

- **Terms of Service URL**: `https://clippia.suevich.com/terms/`
- **Privacy Policy URL**: `https://clippia.suevich.com/privacy/`
- **Redirect URI**: `https://postiz.control.suevich.com/integrations/social/tiktok`

> As URLs terminam com `/` por causa do `trailingSlash: 'always'` no `astro.config.mjs`.

---

## Comandos rápidos (PowerShell)

```powershell
# Navegar e buildar
cd C:\Users\mathe\Videos\clipping\website
pnpm install
pnpm run build

# Deploy via Wrangler
wrangler pages deploy dist --project-name=clippia

# Ver logs de deploy
wrangler pages deployment list --project-name=clippia
```

---

## Troubleshooting

### Build falha com "out of memory"
```bash
# Aumentar memória do Node
NODE_OPTIONS="--max-old-space-size=4096" pnpm run build
```

### Tailwind classes não aplicadas
- Verifique se `content` no `tailwind.config.mjs` cobre `src/pages/en/**/*.astro`
- Rode `pnpm run build` novamente (limpa cache)

### Domínio não aponta
- Aguarde propagação DNS (até 24h, costuma ser minutos no Cloudflare)
- Verifique se o registro CNAME `clippia` aponta para `clippia.pages.dev`
- No dashboard Pages → Custom domains, deve aparecer "Active"

### Redirects não funcionam
- O site é estático; redirects precisam de **Cloudflare Rules** → **Redirect Rules**
- Exemplo: `clippia.suevich.com/terms` → `clippia.suevich.com/terms/` (301)

---

## Estrutura final no Cloudflare Pages

```
clippia.pages.dev/
├── index.html              ← PT Home
├── privacy/
│   └── index.html          ← PT Privacy
├── terms/
│   └── index.html          ← PT Terms
├── en/
│   ├── index.html          ← EN Home
│   ├── privacy/
│   │   └── index.html      ← EN Privacy
│   └── terms/
│       └── index.html      ← EN Terms
└── assets/
    ├── *.css
    └── *.js
```

---

## Atualizações futuras

```bash
cd C:\Users\mathe\Videos\clipping\website
# Editar arquivos em src/
pnpm run build
wrangler pages deploy dist --project-name=clippia
```

Ou, se usando Git: `git push` → deploy automático.