# Vendored Rust crate

`rustls-native-certs/` contains the library source and licenses from
[`rustls-native-certs` 0.8.4](https://crates.io/crates/rustls-native-certs/0.8.4)
by the rustls contributors, upstream commit
`9d1f11e5da42f061c9a5aebbcde48a1b843afff2`. The crate archive SHA-256 is
`dab5152771c58876a2146916e53e35057e1a4dfa2b9df0f0305b07f611fdea4d`.

The local changes preserve the existing PEM loader on WASI, add colon
splitting for `SSL_CERT_DIR`, and return an empty result when the guest has
no configured CA bundle. The archive's licenses are included alongside the
source.
