"""Chunk policy markdown by section, embed with Azure OpenAI, and push to Azure AI Search.
Uses managed identity / Entra ID (DefaultAzureCredential) - no keys in code.
Env: SEARCH_ENDPOINT, AOAI_ENDPOINT, EMBED_DEPLOYMENT (default text-embedding-3-small)
Run with --dry-run to print chunks only (no Azure needed)."""
import os, re, sys, json, glob, hashlib

def chunks(folder):
    for path in sorted(glob.glob(os.path.join(folder, "*.md"))):
        text = open(path, encoding="utf-8").read()
        title = text.splitlines()[0].lstrip("# ").strip()
        ver = (re.search(r"v(\d+\.\d+)", title) or [None, ""])[1]
        doc = os.path.basename(path)[:-3]
        for sec in re.split(r"\n(?=## )", text)[1:]:
            head, _, body = sec.partition("\n")
            yield {"id": hashlib.md5(f"{doc}{head}".encode()).hexdigest(), "doc": doc, "version": ver,
                   "section": f"{title} > {head.lstrip('# ').strip()}", "content": body.strip(),
                   "audience": ["service-rep", "service-manager"]}

def main():
    folder = os.path.join(os.path.dirname(__file__), "..", "policies")
    docs = list(chunks(folder))
    if "--dry-run" in sys.argv:
        for d in docs: print(f"{d['doc']:<28} {d['section'][-40:]:<40} {len(d['content'])} chars")
        print(len(docs), "chunks"); return
    from azure.identity import DefaultAzureCredential
    from openai import AzureOpenAI
    from azure.search.documents import SearchClient
    from azure.search.documents.indexes import SearchIndexClient
    from azure.search.documents.indexes.models import SearchIndex
    cred = DefaultAzureCredential()
    idx = SearchIndex.deserialize(json.load(open(os.path.join(os.path.dirname(__file__), "index.json"))))
    SearchIndexClient(os.environ["SEARCH_ENDPOINT"], cred).create_or_update_index(idx)
    aoai = AzureOpenAI(azure_endpoint=os.environ["AOAI_ENDPOINT"], api_version="2024-10-21",
        azure_ad_token_provider=lambda: cred.get_token("https://cognitiveservices.azure.com/.default").token)
    dep = os.environ.get("EMBED_DEPLOYMENT", "text-embedding-3-small")
    vecs = aoai.embeddings.create(model=dep, input=[d["section"] + "\n" + d["content"] for d in docs]).data
    for d, v in zip(docs, vecs): d["contentVector"] = v.embedding
    r = SearchClient(os.environ["SEARCH_ENDPOINT"], "nw-policies", cred).upload_documents(docs)
    print(sum(x.succeeded for x in r), "of", len(docs), "chunks uploaded")

if __name__ == "__main__":
    main()
