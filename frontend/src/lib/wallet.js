// The reviewer's wallet, through Stellar Wallets Kit (Freighter, xBull, Albedo, Lobstr, Hana, Rabet and others).
// The kit is loaded only when a reviewer opens the signing page. TALA never sees the reviewer's
// secret key: the wallet signs the transaction XDR and returns it.

let kitPromise = null;

async function kit() {
  if (!kitPromise) {
    kitPromise = Promise.all([
      import("@creit.tech/stellar-wallets-kit"),
      import("@creit.tech/stellar-wallets-kit/modules/utils"),
    ]).then(([swk, utils]) => {
      swk.StellarWalletsKit.init({
        modules: utils.defaultModules(),
        network: swk.Networks.TESTNET,
        authModal: { showInstallLabel: true },
      });
      return swk.StellarWalletsKit;
    });
  }
  return kitPromise;
}

/** Open the wallet picker and return the connected account's public key (G...). */
export async function connectWallet() {
  const k = await kit();
  const { address } = await k.authModal();
  return address;
}

/** Ask the connected wallet to sign `xdr` on `networkPassphrase`; returns the signed XDR. */
export async function signWithWallet(xdr, networkPassphrase, address) {
  const k = await kit();
  const { signedTxXdr } = await k.signTransaction(xdr, { networkPassphrase, address });
  if (!signedTxXdr) throw new Error("The wallet returned no signed transaction");
  return signedTxXdr;
}

export async function disconnectWallet() {
  if (!kitPromise) return;
  const k = await kit();
  await k.disconnect();
}

export const shortKey = (key) => (key ? `${key.slice(0, 6)}…${key.slice(-6)}` : "");
