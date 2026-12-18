import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ExternalLink, FileText, PenLine, ShieldCheck, Wallet } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { formatDateTime, shortHash } from "@/lib/format";
import { connectWallet, disconnectWallet, shortKey, signWithWallet } from "@/lib/wallet";
import { Button } from "@/components/ui/button";

const TONE = { slate: "text-slate-700", emerald: "text-emerald-700", red: "text-red-700" };

function Hash({ label, value, tone = "slate" }) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold">{label}</div>
      <div className={`font-mono text-xs break-all ${TONE[tone]}`}>{value}</div>
    </div>
  );
}

function PendingCard({ item, wallet, walletOk, onSigned }) {
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const expired = item.expires_at && new Date(item.expires_at) < new Date();
  const canSign = checked && walletOk && item.unchanged && !expired && !busy;

  const sign = async () => {
    setBusy(true);
    try {
      toast.info("Check the transaction in your wallet and approve it.");
      const signed = await signWithWallet(item.xdr, item.network_passphrase, wallet);
      const { data } = await api.post(`/packages/${item.package_id}/two-party/cosign`, { signed_xdr: signed });
      toast.success(`${item.package_code} recorded on Stellar Testnet with both signatures.`);
      onSigned(data);
    } catch (e) {
      toast.error(e.response?.data?.detail || e.message || "Signing failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5" data-testid={`pending-${item.package_code}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="font-mono font-bold text-[#0B192C]">{item.package_code}</div>
          <div className="text-sm text-slate-600">{item.project_name} · {item.lgu_name}</div>
          {item.milestone && (
            <div className="text-xs text-slate-500 mt-0.5">
              Milestone: {item.milestone.title} · {item.milestone.date}
              {item.milestone.amount != null && ` · ₱${Number(item.milestone.amount).toLocaleString()}`}
            </div>
          )}
        </div>
        <div className="text-right text-xs text-slate-500">
          <div>Signed by TALA {formatDateTime(item.prepared_at)}{item.prepared_by ? ` (${item.prepared_by})` : ""}</div>
          {item.expires_at && <div className={expired ? "text-red-600 font-semibold" : ""}>Signature window {expired ? "closed" : "closes"} {formatDateTime(item.expires_at)}</div>}
        </div>
      </div>

      <div className="mt-4">
        <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1.5">Documents in this package</div>
        <ul className="divide-y divide-slate-100 rounded-lg border border-slate-100">
          {item.documents.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
              <span className="flex items-center gap-2 min-w-0"><FileText className="h-4 w-4 text-slate-400 shrink-0" />
                <span className="truncate">{d.name}</span><span className="text-xs text-slate-400">{d.document_type}</span></span>
              <span className="flex items-center gap-3">
                <span className="font-mono text-[11px] text-slate-400">{shortHash(d.sha256)}</span>
                <span className={`text-xs font-semibold ${d.status === "Approved" ? "text-emerald-700" : "text-amber-700"}`}>{d.status}</span>
              </span>
            </li>
          ))}
        </ul>
        <Link to={`/project/${item.project_id}`} className="text-xs text-emerald-700 hover:underline mt-1.5 inline-block">Open the project to read the documents</Link>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <Hash label="Commitment TALA signed" value={item.commitment} />
        <Hash label="Commitment of the records now" value={item.current_commitment} tone={item.unchanged ? "emerald" : "red"} />
        <Hash label="Transaction" value={item.tx_hash} />
        <Hash label="Attestation account" value={item.account} />
      </div>
      {!item.unchanged && (
        <div className="mt-3 flex gap-2 rounded-lg bg-red-50 p-3 text-sm text-red-800">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          The package changed after TALA signed. Do not sign: ask the administrator to prepare the attestation again.
        </div>
      )}

      <label className="mt-4 flex items-start gap-2 text-sm text-slate-700">
        <input type="checkbox" className="mt-1" checked={checked} onChange={(e) => setChecked(e.target.checked)} data-testid={`confirm-${item.package_code}`} />
        I have read the documents, and I agree that this package, with the commitment above, should be recorded on Stellar Testnet.
      </label>
      <div className="mt-3 flex justify-end">
        <Button onClick={sign} disabled={!canSign} data-testid={`sign-${item.package_code}`} className="bg-[#0B192C] hover:bg-[#13294a]">
          <PenLine className="h-4 w-4" /> {busy ? "Waiting for the wallet…" : "Sign in my wallet and submit"}
        </Button>
      </div>
    </div>
  );
}

export default function ReviewSign() {
  const [config, setConfig] = useState(null);
  const [pending, setPending] = useState([]);
  const [wallet, setWallet] = useState(null);
  const [done, setDone] = useState([]);

  const load = useCallback(() => {
    api.get("/two-party/config").then((r) => setConfig(r.data));
    api.get("/two-party/pending").then((r) => setPending(r.data));
  }, []);
  useEffect(() => { load(); }, [load]);

  const reviewerKey = config?.signers?.reviewer;
  const walletOk = Boolean(wallet && reviewerKey && wallet === reviewerKey);

  const connect = async () => {
    try {
      setWallet(await connectWallet());
    } catch (e) {
      toast.error(e.message || "Could not connect a wallet");
    }
  };
  const disconnect = async () => {
    await disconnectWallet();
    setWallet(null);
  };

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-8">
      <h1 className="text-3xl font-extrabold tracking-tight text-[#0B192C] mb-1">Review and sign</h1>
      <p className="text-slate-500 mb-6 max-w-3xl">
        TALA has signed these attestations. Each is recorded on Stellar only when you add your signature from your own wallet,
        so TALA cannot record or replace a commitment without you. Your secret key never leaves your wallet.
      </p>

      {config && !config.enabled && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">Two-party attestation is not configured on this TALA server.</div>
      )}

      {config?.enabled && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 mb-6" data-testid="wallet-card">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <Wallet className="h-6 w-6 text-[#0B192C]" />
              <div>
                <div className="font-semibold text-[#0B192C]">{wallet ? `Wallet connected: ${shortKey(wallet)}` : "No wallet connected"}</div>
                <div className="text-xs text-slate-500">Reviewer key on the attestation account: <span className="font-mono">{reviewerKey}</span></div>
              </div>
            </div>
            {wallet ? (
              <Button variant="outline" size="sm" onClick={disconnect}>Disconnect</Button>
            ) : (
              <Button size="sm" onClick={connect} data-testid="connect-wallet" className="bg-[#0B192C] hover:bg-[#13294a]">Connect wallet</Button>
            )}
          </div>
          {wallet && !walletOk && (
            <div className="mt-3 flex gap-2 rounded-lg bg-red-50 p-3 text-sm text-red-800" data-testid="wrong-wallet">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              This wallet is not the reviewer key on the attestation account, so its signature would not count. Switch to the reviewer account in your wallet.
            </div>
          )}
          {walletOk && (
            <div className="mt-3 flex gap-2 text-sm text-emerald-700"><CheckCircle2 className="h-4 w-4 mt-0.5" /> This wallet holds the reviewer key.</div>
          )}
        </div>
      )}

      {done.map((pkg) => (
        <div key={pkg.id} className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4" /> {pkg.package_code} attested by TALA and you in ledger {pkg.stellar_ledger}.</span>
          <a href={pkg.explorer_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-mono text-xs hover:underline">{shortHash(pkg.stellar_tx)} <ExternalLink className="h-3 w-3" /></a>
        </div>
      ))}

      {config?.enabled && pending.length === 0 && (
        <div className="rounded-xl border border-dashed border-slate-300 p-10 text-center text-slate-500">Nothing is waiting for your signature.</div>
      )}
      <div className="space-y-4">
        {pending.map((item) => (
          <PendingCard key={item.package_id} item={{ ...item, network_passphrase: config?.network_passphrase }}
            wallet={wallet} walletOk={walletOk}
            onSigned={(pkg) => { setDone((d) => [pkg, ...d]); setPending((p) => p.filter((x) => x.package_id !== item.package_id)); }} />
        ))}
      </div>
    </div>
  );
}
