# Deploy Guide: TCM Golden Age Multiplane Showcase

`./dist/` is a self-contained, production-optimized static bundle (zero backend server required) ready for **Cloudflare Workers Static Assets** or **GitHub Pages**.

## Path A (Recommended): GitHub + Cloudflare Workers Static Assets

1. Sign in to GitHub and push this folder as a new repo under `jbrinso2`:
   ```bash
   gh auth login
   git init -b main
   git add .
   git commit -m "Initial TCM multiplane showcase release"
   gh repo create tcm-multiplane-showcase --public --source=. --remote=origin --push
   ```
2. Deploy to Cloudflare Workers using either option:
   - **Dashboard (zero CLI):** Cloudflare Dashboard -> **Workers & Pages** -> **Create** -> connect `jbrinso2/tcm-multiplane-showcase` (leave build command empty; `wrangler.jsonc` already points `assets.directory` to `./dist`).
   - **CLI:**
     ```bash
     npx wrangler login
     npx wrangler deploy
     ```

## Path B: GitHub Pages Mirror

After pushing to `jbrinso2/tcm-multiplane-showcase`:

1. Open GitHub repo **Settings** -> **Pages**.
2. Under **Build and deployment**, select **GitHub Actions**.
3. The included `.github/workflows/pages.yml` workflow publishes `./dist/` automatically to `https://jbrinso2.github.io/tcm-multiplane-showcase/`.

## Rebuilding `./dist/` After Adding Scenes

```bash
PYTHONDONTWRITEBYTECODE=1 python3 build_dist.py
```

`build_dist.py` encodes opaque B&W plates, thumbs, and `og-preview.jpg` as high-quality `4:2:0` JPEG, encodes tangent-space RGB normal maps as zero-subsampling `4:4:4` JPEG (preserving exact shader vectors), and recompresses transparent RGBA cutouts losslessly with vectorized PNG row filtering + `zlib` level 9.

## Deep-Link Share URLs

- `?scene=nocturne` (or `toast-of-new-york`, `swing-time`, `indiscreet`)
- `&mode=popout` (or `deck`, `opposing`, `vertical`)
- `&spotlight=1` (opens with the adaptive WebGL Noir Spotlight enabled)
