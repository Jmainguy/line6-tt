use anyhow::{Context, Result, bail, ensure};
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::Path;

pub const MESSAGE_TYPE_SYNC: u32 = 1;
pub const MAX_PRESET_BYTES: usize = 65_536;
pub const TT_DEVICE_ID: u64 = 0x0020_0002;
pub const AGENT_CHUNK_BYTES: usize = 32;
pub const AGENT_UPLOAD_CHUNK_BYTES: usize = 40;
pub const TT261_SAVED_SYMBOL_OBJECT_SHA256: &str =
    "ccaaac522ed7d94f0091a778fbc8fbb7b08c314b36eb128181f7f25f02249442";
const AGENT_REQUEST_MAGIC: &[u8; 4] = b"LBRQ";
const AGENT_RESPONSE_MAGIC: &[u8; 4] = b"LBRS";
const AGENT_PROTOCOL_VERSION: u32 = 1;
const AGENT_UPLOAD_PROTOCOL_VERSION: u32 = 1;
const REQUIRED_TONE_GROUPS: [&str; 12] = [
    "amp",
    "cab",
    "compressor",
    "eq",
    "fx1",
    "fx2",
    "fx3",
    "gate",
    "global",
    "reverb",
    "volume",
    "wah",
];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[repr(u32)]
pub enum Command {
    Version = 1,
    SymbolTableSize = 2,
    SymbolTable = 3,
    Handshake = 4,
    PresetCount = 5,
    PresetName = 6,
    PresetUuid = 7,
    PresetChecksum = 8,
    MovePreset = 9,
    PresetFileSize = 10,
    GetPresetFile = 11,
    SetPresetFile = 12,
    LoadHardwarePreset = 13,
    PresetInfo = 14,
}

#[derive(Debug, Eq, PartialEq)]
pub struct Upload<'a> {
    pub request: Vec<u8>,
    pub payload: &'a [u8],
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct PresetInfo {
    pub uuid: u64,
    pub checksum: u32,
    pub file_size: u32,
    pub name: Vec<u8>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct PresetSummary {
    pub format_version: u64,
    pub device: u64,
    pub device_version: u64,
    pub name: String,
}

#[derive(Clone, Debug, Eq, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct BankEntry {
    pub index: u32,
    pub file: String,
    pub bytes: u32,
    pub sha256: String,
    pub hardware_name: String,
    pub json_name: String,
    pub uuid: u64,
    pub checksum: u32,
}

#[derive(Clone, Debug, Eq, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct BankManifest {
    pub format: String,
    pub product: String,
    pub firmware_raw: u32,
    pub preset_count: u32,
    pub entries: Vec<BankEntry>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct VerifiedBank {
    pub firmware_raw: u32,
    pub preset_count: u32,
    pub total_bytes: u64,
}

#[derive(Clone, Debug, Eq, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct RawBankEntry {
    pub index: u32,
    pub file: String,
    pub bytes: u32,
    pub sha256: String,
    pub hardware_name: String,
    pub uuid: u64,
    pub firmware_checksum: u32,
}

#[derive(Clone, Debug, Eq, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct RawBankManifest {
    pub format: String,
    pub product: String,
    pub firmware_raw: u32,
    pub entries: Vec<RawBankEntry>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq, Deserialize, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum UploadJournalState {
    Prepared,
    WriteStarted,
    CandidateVerified,
    Committed,
    RestoreStarted,
    Restored,
}

#[derive(Clone, Debug, Eq, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct UploadJournal {
    pub format: String,
    pub product: String,
    pub firmware_raw: u32,
    pub index: u32,
    pub backup_directory: String,
    pub original_file: String,
    pub original_sha256: String,
    pub original_uuid: u64,
    pub original_firmware_checksum: u32,
    pub candidate_sha256: String,
    pub state: UploadJournalState,
}

#[derive(Clone, Copy, Debug)]
pub struct BankPreset<'a> {
    pub info: &'a PresetInfo,
    pub data: &'a [u8],
}

#[derive(Clone, Copy, Debug)]
pub struct RawBankPreset<'a> {
    pub info: &'a PresetInfo,
    pub data: &'a [u8],
}

#[derive(Clone, Debug, Eq, PartialEq, Serialize)]
pub struct RawPresetRecord {
    pub offset: u32,
    pub end: u32,
    pub stored_key: u32,
    pub tag: u16,
    pub payload_hex: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub raw_u32: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub property_symbol: Option<ResolvedStoredSymbol>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub value_symbol: Option<ResolvedStoredSymbol>,
}

#[derive(Clone, Debug, Eq, PartialEq, Serialize)]
pub struct RawPresetReport {
    pub bytes: u32,
    pub records: Vec<RawPresetRecord>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub structure: Option<RawPresetStructure>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub symbol_map_object_sha256: Option<String>,
    pub symbol_remapping_applied: bool,
    pub nesting_validated: bool,
    pub replay_authorized: bool,
}

#[derive(Clone, Debug, Eq, PartialEq, Serialize)]
pub struct RawPresetObject {
    pub index: u32,
    pub parent: Option<u32>,
    pub object_symbol_stored: u32,
    pub model_symbols_stored: Vec<u32>,
    pub property_record_offsets: Vec<u32>,
}

#[derive(Clone, Debug, Eq, PartialEq, Serialize)]
pub struct RawPresetStructure {
    pub objects: Vec<RawPresetObject>,
    pub metadata_record_offsets: Vec<u32>,
}

#[derive(Clone, Debug, Serialize)]
pub struct ToneDocument {
    pub schema: &'static str,
    pub native_sha256: String,
    pub native_bytes: u32,
    pub objects: Vec<ToneDocumentObject>,
    pub replay_authorized: bool,
}

#[derive(Clone, Debug, Serialize)]
pub struct ToneDocumentObject {
    pub index: u32,
    pub parent: Option<u32>,
    pub object: String,
    pub models: Vec<String>,
    pub properties: Vec<ToneDocumentProperty>,
}

#[derive(Clone, Debug, Serialize)]
pub struct ToneDocumentProperty {
    pub name: String,
    pub tag: u16,
    pub raw_bits: u32,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub boolean: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub integer: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub scalar: Option<f32>,
}

#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TonePatch {
    pub schema: String,
    pub edits: Vec<TonePatchEdit>,
}

#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TonePatchEdit {
    pub object: String,
    pub model: String,
    pub property: String,
    pub boolean: Option<bool>,
    pub scalar: Option<f32>,
    pub integer: Option<u32>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct L6PresetImportSummary {
    pub source_device: u64,
    pub source_name: String,
    pub metadata_name_imported: bool,
    pub metadata_tnid_imported: bool,
    pub metadata_tweak_imported: bool,
    pub objects_rebuilt: u32,
    pub native_bytes: u32,
    pub native_sha256: String,
}

const PROPERTY_SEMANTICS_V5_SHA256: &str =
    "2d5d824d17aa34be625dbf856d5816e6517ba9ef1856598307bf05a103c410b0";

#[derive(Clone, Debug, Eq, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct ResolvedStoredSymbol {
    pub stored_id: u32,
    pub runtime_id: u32,
    pub name: String,
}

#[derive(Clone, Debug, Eq, PartialEq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SavedSymbolMapEntry {
    pub stored_id: u32,
    pub runtime_id: Option<u32>,
    pub name: Option<String>,
}

#[derive(Clone, Debug, Eq, PartialEq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SavedSymbolMap {
    pub object_sha256: String,
    pub object_offset: u64,
    pub object_bytes: u64,
    pub version: u32,
    pub stored_count: u32,
    pub runtime_count: u32,
    pub entries: Vec<SavedSymbolMapEntry>,
    pub firmware_catalog_sha256: String,
    pub current_device_state: bool,
}

pub fn decode_raw_preset(data: &[u8]) -> Result<RawPresetReport> {
    ensure!(!data.is_empty(), "raw preset cannot be empty");
    ensure!(
        data.len() <= 4096,
        "raw preset exceeds working-store object bound"
    );
    let mut offset = 0_usize;
    let mut records = Vec::new();
    while offset < data.len() {
        let start = offset;
        ensure!(
            data.len() - offset >= 6,
            "truncated raw-preset header at {start}"
        );
        let stored_key = u32::from_le_bytes(data[offset..offset + 4].try_into()?);
        let tag = u16::from_le_bytes(data[offset + 4..offset + 6].try_into()?);
        offset += 6;
        let size = match tag {
            0 => 0,
            1 | 2 | 3 | 7 => 4,
            4 | 6 => {
                ensure!(
                    data.len() - offset >= 4,
                    "truncated raw-preset length at {start}"
                );
                let size = u32::from_le_bytes(data[offset..offset + 4].try_into()?) as usize;
                offset += 4;
                size
            }
            _ => bail!("unsupported raw-preset tag {tag} at {start}"),
        };
        ensure!(
            size <= data.len() - offset,
            "truncated raw-preset payload at {start}"
        );
        let payload = &data[offset..offset + size];
        offset += size;
        records.push(RawPresetRecord {
            offset: start as u32,
            end: offset as u32,
            stored_key,
            tag,
            payload_hex: hex_bytes(payload),
            raw_u32: matches!(tag, 1 | 2 | 3 | 7)
                .then(|| u32::from_le_bytes(payload.try_into().expect("four-byte tagged value"))),
            property_symbol: None,
            value_symbol: None,
        });
    }
    Ok(RawPresetReport {
        bytes: data.len() as u32,
        records,
        structure: None,
        symbol_map_object_sha256: None,
        symbol_remapping_applied: false,
        nesting_validated: false,
        replay_authorized: false,
    })
}

fn decode_hex_payload(text: &str) -> Result<Vec<u8>> {
    ensure!(
        text.len().is_multiple_of(2),
        "raw-preset payload hex has odd length"
    );
    text.as_bytes()
        .chunks_exact(2)
        .map(|pair| {
            let pair = std::str::from_utf8(pair)?;
            u8::from_str_radix(pair, 16).context("raw-preset payload is not hexadecimal")
        })
        .collect()
}

/// Re-encode a decoded working-store object without interpreting or changing it.
/// This is an identity/serializer gate only; it does not authorize device replay.
pub fn encode_raw_preset(report: &RawPresetReport) -> Result<Vec<u8>> {
    ensure!(!report.records.is_empty(), "raw preset has no records");
    let mut output = Vec::with_capacity(report.bytes as usize);
    for record in &report.records {
        ensure!(
            record.offset as usize == output.len(),
            "raw-preset record offsets are not contiguous"
        );
        let payload = decode_hex_payload(&record.payload_hex)?;
        let expected = match record.tag {
            0 => 0,
            1 | 2 | 3 | 7 => 4,
            4 | 6 => payload.len(),
            _ => bail!(
                "unsupported raw-preset tag {} at {}",
                record.tag,
                record.offset
            ),
        };
        ensure!(
            payload.len() == expected,
            "raw-preset payload length disagrees with tag at {}",
            record.offset
        );
        if matches!(record.tag, 1 | 2 | 3 | 7) {
            ensure!(
                record.raw_u32 == Some(u32::from_le_bytes(payload.as_slice().try_into()?)),
                "raw-preset integer annotation disagrees at {}",
                record.offset
            );
        } else {
            ensure!(
                record.raw_u32.is_none(),
                "raw-preset non-integer has an integer annotation at {}",
                record.offset
            );
        }
        output.extend_from_slice(&record.stored_key.to_le_bytes());
        output.extend_from_slice(&record.tag.to_le_bytes());
        if matches!(record.tag, 4 | 6) {
            output.extend_from_slice(&u32::try_from(payload.len())?.to_le_bytes());
        }
        output.extend_from_slice(&payload);
        ensure!(
            record.end as usize == output.len(),
            "raw-preset record end disagrees at {}",
            record.offset
        );
    }
    ensure!(
        output.len() == report.bytes as usize,
        "raw-preset report byte count disagrees"
    );
    ensure!(
        output.len() <= 4096,
        "raw preset exceeds working-store object bound"
    );
    Ok(output)
}

fn parse_symbol_catalog(data: &[u8]) -> Result<Vec<String>> {
    ensure!(data.len() >= 8, "symbol catalog is shorter than its header");
    let count = usize::try_from(u32::from_le_bytes(data[0..4].try_into()?))?;
    ensure!(
        usize::try_from(u32::from_le_bytes(data[4..8].try_into()?))? == data.len(),
        "symbol catalog declared size mismatch"
    );
    let pool_offset = count
        .checked_mul(12)
        .and_then(|value| value.checked_add(8))
        .context("symbol catalog entry overflow")?;
    ensure!(
        pool_offset <= data.len(),
        "symbol catalog entries exceed file"
    );
    let mut names = Vec::with_capacity(count);
    for runtime_id in 0..count {
        let entry = 8 + runtime_id * 12;
        let offset = usize::try_from(u32::from_le_bytes(data[entry..entry + 4].try_into()?))?;
        let expected_crc = u32::from_le_bytes(data[entry + 4..entry + 8].try_into()?);
        let length = usize::try_from(u32::from_le_bytes(data[entry + 8..entry + 12].try_into()?))?;
        let start = pool_offset
            .checked_add(offset)
            .context("symbol string overflow")?;
        let end = start
            .checked_add(length)
            .context("symbol string overflow")?;
        ensure!(
            end < data.len() && data[end] == 0,
            "symbol {runtime_id} has invalid bounds"
        );
        let raw = &data[start..end];
        ensure!(
            crc32fast::hash(raw) == expected_crc,
            "symbol {runtime_id} CRC mismatch"
        );
        names.push(std::str::from_utf8(raw)?.to_owned());
    }
    Ok(names)
}

pub fn apply_tt261_saved_symbol_map(
    report: &mut RawPresetReport,
    map_json: &[u8],
    firmware_catalog: &[u8],
) -> Result<()> {
    ensure!(
        !report.symbol_remapping_applied && report.symbol_map_object_sha256.is_none(),
        "symbol map already applied"
    );
    let map: SavedSymbolMap = serde_json::from_slice(map_json)?;
    ensure!(
        map.object_sha256 == TT261_SAVED_SYMBOL_OBJECT_SHA256,
        "unrecognized TT 2.61 saved symbol object"
    );
    ensure!(
        map.object_offset == 0x0900_0600,
        "unexpected symbol object offset"
    );
    ensure!(
        map.object_bytes == 0x001f_fc00,
        "unexpected symbol object size"
    );
    ensure!(
        map.version == 0x0261_0000,
        "unexpected symbol-map firmware version"
    );
    ensure!(map.stored_count == 953, "unexpected stored symbol count");
    ensure!(map.runtime_count == 944, "unexpected runtime symbol count");
    ensure!(
        !map.current_device_state,
        "saved symbol map mislabeled as current state"
    );
    ensure!(
        sha256_hex(firmware_catalog) == map.firmware_catalog_sha256,
        "firmware symbol catalog SHA-256 mismatch"
    );
    let catalog = parse_symbol_catalog(firmware_catalog)?;
    ensure!(
        catalog.len() == map.runtime_count as usize,
        "runtime catalog count mismatch"
    );
    ensure!(
        map.entries.len() == map.stored_count as usize,
        "stored map count mismatch"
    );
    let mut seen_runtime = BTreeSet::new();
    for (stored_id, entry) in map.entries.iter().enumerate() {
        ensure!(
            entry.stored_id as usize == stored_id,
            "stored map is not contiguous"
        );
        match (entry.runtime_id, entry.name.as_deref()) {
            (None, None) => {}
            (Some(runtime_id), Some(name)) => {
                let runtime = usize::try_from(runtime_id)?;
                ensure!(runtime < catalog.len(), "runtime symbol is out of range");
                ensure!(catalog[runtime] == name, "runtime symbol name mismatch");
                ensure!(
                    seen_runtime.insert(runtime_id),
                    "duplicate runtime symbol mapping"
                );
            }
            _ => bail!("symbol map has partially resolved entry {stored_id}"),
        }
    }
    ensure!(
        seen_runtime.len() == map.runtime_count as usize,
        "symbol map does not cover every runtime symbol"
    );

    let resolve = |stored_id: u32| -> Result<ResolvedStoredSymbol> {
        let entry = map
            .entries
            .get(usize::try_from(stored_id)?)
            .context("stored symbol is out of range")?;
        Ok(ResolvedStoredSymbol {
            stored_id,
            runtime_id: entry.runtime_id.context("stored symbol is unmapped")?,
            name: entry.name.clone().context("stored symbol name is absent")?,
        })
    };
    let mut remaining_properties = 0_u32;
    let record_count = report.records.len();
    for record in &mut report.records {
        if remaining_properties != 0 {
            record.property_symbol = Some(resolve(record.stored_key)?);
            remaining_properties -= 1;
        } else if record.stored_key == 0x8000_0006 {
            ensure!(
                record.tag == 2,
                "property count has wrong tag at {}",
                record.offset
            );
            remaining_properties = record.raw_u32.expect("tag 2 has raw value");
            ensure!(
                remaining_properties as usize <= record_count,
                "property count exceeds record stream"
            );
        }
        if record.tag == 7 {
            record.value_symbol = Some(resolve(record.raw_u32.expect("tag 7 has raw value"))?);
        }
    }
    ensure!(remaining_properties == 0, "unfinished property block");
    report.symbol_map_object_sha256 = Some(map.object_sha256);
    report.symbol_remapping_applied = true;
    Ok(())
}

/// Change one uniquely named fixed-width property while preserving the native
/// record grammar and its original type tag. This deliberately cannot change
/// models, insert properties, or resize an object.
pub fn edit_raw_property_bits(
    report: &mut RawPresetReport,
    object: Option<&str>,
    model: Option<&str>,
    property: &str,
    bits: u32,
) -> Result<u32> {
    edit_raw_property_bits_with_integer_max(report, object, model, property, bits, 1)
}

fn edit_raw_property_bits_with_integer_max(
    report: &mut RawPresetReport,
    object: Option<&str>,
    model: Option<&str>,
    property: &str,
    bits: u32,
    integer_maximum: u32,
) -> Result<u32> {
    ensure!(
        report.symbol_remapping_applied,
        "raw property edit requires the pinned symbol map"
    );
    ensure!(
        report.nesting_validated,
        "raw property edit requires structural validation"
    );
    let structure = report
        .structure
        .as_ref()
        .context("validated raw preset lacks structure")?;
    let symbol_name = |stored_id: u32| {
        report
            .records
            .iter()
            .filter_map(|record| record.value_symbol.as_ref())
            .find(|symbol| symbol.stored_id == stored_id)
            .map(|symbol| symbol.name.as_str())
    };
    let matches = report
        .records
        .iter()
        .enumerate()
        .filter(|(_, record)| {
            if record
                .property_symbol
                .as_ref()
                .is_none_or(|symbol| symbol.name != property)
            {
                return false;
            }
            let Some(owner) = structure
                .objects
                .iter()
                .find(|candidate| candidate.property_record_offsets.contains(&record.offset))
            else {
                return false;
            };
            let object_matches =
                object.is_none_or(|wanted| symbol_name(owner.object_symbol_stored) == Some(wanted));
            let model_matches = model.is_none_or(|wanted| {
                owner
                    .model_symbols_stored
                    .iter()
                    .any(|stored| symbol_name(*stored) == Some(wanted))
            });
            object_matches && model_matches
        })
        .map(|(index, _)| index)
        .collect::<Vec<_>>();
    ensure!(!matches.is_empty(), "raw property name is absent");
    ensure!(
        matches.len() == 1,
        "raw property name is ambiguous in this preset"
    );
    let record = &mut report.records[matches[0]];
    match record.tag {
        1 => ensure!(bits <= 1, "boolean property value must be 0 or 1"),
        2 => ensure!(
            bits <= integer_maximum,
            "integer property exceeds the admitted enum domain"
        ),
        3 => ensure!(
            f32::from_bits(bits).is_finite(),
            "float property must be finite"
        ),
        _ => bail!("raw property type is not editable"),
    }
    let original = record
        .raw_u32
        .context("fixed-width property lacks raw value")?;
    record.raw_u32 = Some(bits);
    record.payload_hex = hex_bytes(&bits.to_le_bytes());
    Ok(original)
}

/// Project a validated, symbol-resolved native object into a stable named JSON
/// document. The native bytes remain authoritative; this view never grants
/// replay and deliberately preserves exact raw bits beside interpreted values.
pub fn tone_document(report: &RawPresetReport, native: &[u8]) -> Result<ToneDocument> {
    ensure!(
        report.symbol_remapping_applied,
        "tone export requires the pinned symbol map"
    );
    ensure!(
        report.nesting_validated,
        "tone export requires structural validation"
    );
    ensure!(
        encode_raw_preset(report)? == native,
        "tone export native bytes disagree with report"
    );
    let structure = report
        .structure
        .as_ref()
        .context("validated preset lacks structure")?;
    let symbol_name = |stored_id: u32| -> Result<String> {
        report
            .records
            .iter()
            .filter_map(|record| record.value_symbol.as_ref())
            .find(|symbol| symbol.stored_id == stored_id)
            .map(|symbol| symbol.name.clone())
            .with_context(|| format!("stored symbol {stored_id} has no resolved name"))
    };
    let mut objects = Vec::with_capacity(structure.objects.len());
    for object in &structure.objects {
        let mut properties = Vec::with_capacity(object.property_record_offsets.len());
        for offset in &object.property_record_offsets {
            let record = report
                .records
                .iter()
                .find(|record| record.offset == *offset)
                .with_context(|| format!("property record offset {offset} is absent"))?;
            let name = record
                .property_symbol
                .as_ref()
                .context("property lacks resolved name")?
                .name
                .clone();
            let bits = record.raw_u32.context("tone property is not fixed-width")?;
            let (boolean, integer, scalar) = match record.tag {
                1 => {
                    ensure!(bits <= 1, "boolean property is not canonical 0/1");
                    (Some(bits != 0), None, None)
                }
                2 => (None, Some(bits), None),
                3 => {
                    let value = f32::from_bits(bits);
                    ensure!(value.is_finite(), "scalar property is not finite");
                    (None, None, Some(value))
                }
                tag => bail!("property {name} has unsupported editor tag {tag}"),
            };
            properties.push(ToneDocumentProperty {
                name,
                tag: record.tag,
                raw_bits: bits,
                boolean,
                integer,
                scalar,
            });
        }
        objects.push(ToneDocumentObject {
            index: object.index,
            parent: object.parent,
            object: symbol_name(object.object_symbol_stored)?,
            models: object
                .model_symbols_stored
                .iter()
                .map(|stored| symbol_name(*stored))
                .collect::<Result<_>>()?,
            properties,
        });
    }
    Ok(ToneDocument {
        schema: "line6-tt-tone-document-v1",
        native_sha256: sha256_hex(native),
        native_bytes: native.len().try_into()?,
        objects,
        replay_authorized: false,
    })
}

fn rebase_raw_preset(report: &mut RawPresetReport) -> Result<()> {
    let mut offset = 0_u32;
    for record in &mut report.records {
        let payload = decode_hex_payload(&record.payload_hex)?;
        let header = if matches!(record.tag, 4 | 6) {
            10_u32
        } else {
            6_u32
        };
        record.offset = offset;
        offset = offset
            .checked_add(header)
            .and_then(|value| value.checked_add(payload.len().try_into().ok()?))
            .context("rebased preset size overflow")?;
        record.end = offset;
    }
    ensure!(offset <= 4096, "rebuilt preset exceeds working-store bound");
    report.bytes = offset;
    report.structure = None;
    report.nesting_validated = false;
    report.replay_authorized = false;
    validate_raw_preset_structure(report)
}

fn l6_json_object<'a>(value: &'a Value, path: &str) -> Result<&'a Map<String, Value>> {
    value
        .as_object()
        .with_context(|| format!("{path} must be a JSON object"))
}

fn l6_json_bool(value: &Value, path: &str) -> Result<bool> {
    if let Some(value) = value.as_bool() {
        return Ok(value);
    }
    if let Some(value) = value.as_u64() {
        ensure!(value <= 1, "{path} numeric boolean must be 0 or 1");
        return Ok(value != 0);
    }
    bail!("{path} must be a boolean or numeric 0/1")
}

fn l6_json_scalar(value: &Value, path: &str) -> Result<f32> {
    let value = value
        .as_f64()
        .with_context(|| format!("{path} must be numeric"))? as f32;
    ensure!(value.is_finite(), "{path} must be finite");
    Ok(value)
}

fn tt_live_cab_for_studio(studio: &str) -> Result<String> {
    let base = studio
        .strip_suffix("Studio")
        .with_context(|| format!("cabinet model {studio} lacks Studio suffix"))?;
    let live_base = match base {
        "2x12ClassAFawn" => "2x12ClassA",
        "4x10Tweed" => "4x10TweedBMan",
        other => other,
    };
    let candidate = match live_base {
        "1x10G-Brand" => "1x10G-Brand2x12".to_owned(),
        other => format!("{other}Live2x12"),
    };
    Ok(candidate)
}

/// Exact non-Aeon mapping used by the app's
/// `GetDSPSlotForGroupAndParam(false, ...)` metadata serializer.
fn tt_tweak_target(group: &str, parameter: &str) -> Result<(&'static str, String)> {
    if parameter.starts_with('@') {
        let parameter = match (group, parameter) {
            ("cab", "@enabled") => "CabEnable",
            ("gate", "@enabled") => "GateEnable",
            ("compressor", "@enabled") => "PostCompEnable",
            ("eq", "@enabled") => "PostEQEnable",
            ("wah", "@enabled") => "WahEnable",
            ("volume", "@enabled") => "VolumePedalEnable",
            ("fx1", "@enabled") => "FX1Enable",
            ("fx2", "@enabled") => "FX2Enable",
            ("fx3", "@enabled") => "FX3Enable",
            ("reverb", "@enabled") => "FX4Enable",
            ("volume", "@post") => "VolumePost",
            ("fx1", "@post") => "FX1Post",
            ("fx2", "@post") => "FX2Post",
            ("fx3", "@post") => "FX3Post",
            ("reverb", "@post") => "FX4Post",
            ("fx1", "@mix") => "FX1Mix",
            ("fx2", "@mix") => "FX2Mix",
            ("fx3", "@mix") => "FX3Mix",
            ("reverb", "@mix") => "FX4Mix",
            ("fx1", "@mixtype") => "FX1MixType",
            ("fx2", "@mixtype") => "FX2MixType",
            ("fx3", "@mixtype") => "FX3MixType",
            ("amp", "@volume") => "ChannelVolume",
            _ => bail!("unsupported TT tweak target {group}.{parameter}"),
        };
        return Ok(("GuitarProc", parameter.to_owned()));
    }

    if group == "cab" && parameter == "Level" {
        return Ok(("Air", "Level".to_owned()));
    }
    let slot = match group {
        "gate" => "Gate",
        "volume" => "VolumePedal",
        "wah" => "Wah",
        "fx1" => "FX1",
        "fx2" => "FX2",
        "fx3" => "FX3",
        "reverb" => "FX4",
        "amp" => "Amp",
        "cab" => "StudioCab",
        "compressor" => "PostComp",
        "eq" => "PostEQ",
        _ => bail!("unsupported TT tweak group {group}"),
    };
    Ok((slot, parameter.to_owned()))
}

fn metadata_record_index(report: &RawPresetReport, key: u32, tag: u16) -> Result<usize> {
    let metadata = &report
        .structure
        .as_ref()
        .context("native template structure missing")?
        .metadata_record_offsets;
    let records = report
        .records
        .iter()
        .enumerate()
        .filter(|(_, record)| {
            metadata.contains(&record.offset) && record.stored_key == key && record.tag == tag
        })
        .map(|(index, _)| index)
        .collect::<Vec<_>>();
    ensure!(
        records.len() == 1,
        "native metadata key {key} tag {tag} is absent or ambiguous"
    );
    Ok(records[0])
}

/// Convert the `tone` portion of an official AMPLIFi `L6Preset` v5 JSON file
/// into the TT's native working-store representation. The supplied native
/// template contributes only its hierarchy and bank metadata; every tone
/// model, parameter, routing flag, mix, enable, channel-volume, cab/mic and
/// tempo value is rebuilt from JSON. Metadata is template-preserved by
/// default; callers may independently request the name or the complete
/// executable-proven six-record TT metadata mapping. The result remains
/// replay-locked until a live transaction supplies the write gate.
pub fn import_l6preset_tone(
    template: &mut RawPresetReport,
    preset_json: &[u8],
    saved_map_bytes: &[u8],
    semantic_catalog: &[u8],
    import_name: bool,
    import_metadata: bool,
) -> Result<L6PresetImportSummary> {
    ensure!(
        template.symbol_remapping_applied && template.nesting_validated,
        "L6Preset import requires a resolved, validated native template"
    );
    ensure!(
        sha256_hex(semantic_catalog) == PROPERTY_SEMANTICS_V5_SHA256,
        "tone semantic catalog hash mismatch"
    );
    let preset: Value = serde_json::from_slice(preset_json)?;
    ensure!(preset["schema"] == "L6Preset", "unexpected preset schema");
    ensure!(preset["version"] == 5, "unexpected preset format version");
    let data = l6_json_object(&preset["data"], "data")?;
    let source_device = data
        .get("device")
        .and_then(Value::as_u64)
        .context("data.device must be an integer")?;
    ensure!(
        matches!(
            source_device,
            0x0020_0001 | 0x0020_0002 | 0x0020_0003 | 0x0020_0005 | 0x0020_0007
        ),
        "preset device is not accepted by the stock TT family importer"
    );
    let source_name = data
        .get("meta")
        .and_then(Value::as_object)
        .and_then(|meta| meta.get("name"))
        .and_then(Value::as_str)
        .context("data.meta.name must be a string")?
        .to_owned();
    ensure!(source_name.len() <= 68, "preset name exceeds TT bound");
    let tone = l6_json_object(
        data.get("tone").context("data.tone is missing")?,
        "data.tone",
    )?;
    for group in REQUIRED_TONE_GROUPS {
        ensure!(
            tone.contains_key(group),
            "required tone group {group} is missing"
        );
    }

    let semantic: Value = serde_json::from_slice(semantic_catalog)?;
    ensure!(
        semantic["schema"] == "line6-tt-property-semantics-v5",
        "unexpected tone semantic catalog schema"
    );
    let models = semantic["models"]
        .as_array()
        .context("semantic catalog models missing")?;
    let groups = semantic["groups"]
        .as_array()
        .context("semantic catalog groups missing")?;
    let saved_map: SavedSymbolMap = serde_json::from_slice(saved_map_bytes)?;
    ensure!(
        template.symbol_map_object_sha256.as_deref() == Some(&saved_map.object_sha256),
        "saved symbol map does not match native template"
    );
    let saved_symbol = |name: &str| -> Result<ResolvedStoredSymbol> {
        let entry = saved_map
            .entries
            .iter()
            .find(|entry| entry.name.as_deref() == Some(name))
            .with_context(|| format!("symbol {name} is absent from saved TT map"))?;
        Ok(ResolvedStoredSymbol {
            stored_id: entry.stored_id,
            runtime_id: entry.runtime_id.context("saved symbol is unmapped")?,
            name: name.to_owned(),
        })
    };
    let semantic_model = |name: &str| -> Result<&Value> {
        models
            .iter()
            .find(|model| model["name"] == name)
            .with_context(|| format!("model {name} is absent from semantic catalog"))
    };
    let validate_model_group = |object: &str, model: &Value| -> Result<()> {
        let model_index = model["model_index"]
            .as_u64()
            .context("semantic model index missing")?;
        let group = groups
            .iter()
            .find(|group| group["name"] == object)
            .with_context(|| format!("semantic group {object} is absent"))?;
        ensure!(
            group["members"]
                .as_array()
                .context("semantic group members missing")?
                .iter()
                .any(|member| member.as_u64() == Some(model_index)),
            "model {} does not belong to object {object}",
            model["name"].as_str().unwrap_or("<unnamed>")
        );
        Ok(())
    };

    let replace_model = |report: &mut RawPresetReport,
                         object_name: &str,
                         model_name: &str,
                         json_parameters: &Map<String, Value>|
     -> Result<()> {
        let model = semantic_model(model_name)?;
        validate_model_group(object_name, model)?;
        let structure = report
            .structure
            .as_ref()
            .context("native template structure missing")?;
        let resolve_name = |stored: u32| -> Option<&str> {
            report
                .records
                .iter()
                .filter_map(|record| record.value_symbol.as_ref())
                .find(|symbol| symbol.stored_id == stored)
                .map(|symbol| symbol.name.as_str())
        };
        let object = structure
            .objects
            .iter()
            .filter(|object| resolve_name(object.object_symbol_stored) == Some(object_name))
            .cloned()
            .collect::<Vec<_>>();
        ensure!(
            object.len() == 1,
            "object {object_name} is absent or ambiguous"
        );
        let object = &object[0];
        ensure!(
            object.model_symbols_stored.len() == 1,
            "object {object_name} does not have exactly one model"
        );
        let start = report
            .records
            .iter()
            .position(|record| {
                record.stored_key == 0x8000_0005
                    && record.tag == 7
                    && record.raw_u32 == Some(object.model_symbols_stored[0])
            })
            .context("native model record missing")?;
        let count_record = report
            .records
            .get(start + 1)
            .context("native property count missing")?;
        ensure!(
            count_record.stored_key == 0x8000_0006 && count_record.tag == 2,
            "native model is not followed by property count"
        );
        let old_count = usize::try_from(
            count_record
                .raw_u32
                .context("native property count value missing")?,
        )?;
        let end = start
            .checked_add(2 + old_count)
            .context("native model segment overflow")?;
        ensure!(
            end <= report.records.len(),
            "native model segment is truncated"
        );

        let selected = saved_symbol(model_name)?;
        let mut model_record = report.records[start].clone();
        model_record.raw_u32 = Some(selected.stored_id);
        model_record.payload_hex = hex_bytes(&selected.stored_id.to_le_bytes());
        model_record.value_symbol = Some(selected);

        let catalog_properties = model["properties"]
            .as_array()
            .context("semantic model properties missing")?;
        let tempo_sync_disabled = json_parameters
            .get("@temposync")
            .map(|value| l6_json_bool(value, &format!("{object_name}.@temposync")))
            .transpose()?
            .is_some_and(|value| !value);
        let mut properties = Vec::new();
        for (json_name, value) in json_parameters {
            if json_name.starts_with('@') || (object_name == "VolumePedal" && json_name == "Volume")
            {
                continue;
            }
            let catalog_name = if model_name == "Screamer" && json_name == "State" {
                "CONTROL"
            } else {
                json_name.as_str()
            };
            let property = catalog_properties
                .iter()
                .find(|property| property["name"] == catalog_name)
                .with_context(|| {
                    format!("property {json_name} is absent from model {model_name}")
                })?;
            let tag = u16::try_from(
                property["value_tag"]
                    .as_u64()
                    .context("semantic property tag missing")?,
            )?;
            let bits = match tag {
                1 => u32::from(l6_json_bool(value, &format!("{object_name}.{json_name}"))?),
                2 => {
                    let raw = if json_name == "SyncSelect" && tempo_sync_disabled {
                        0
                    } else {
                        u32::try_from(value.as_u64().with_context(|| {
                            format!("{object_name}.{json_name} must be an unsigned integer")
                        })?)?
                    };
                    let semantics = &property["semantics"];
                    let minimum = u32::try_from(
                        semantics["minimum"]
                            .as_u64()
                            .context("integer property minimum missing")?,
                    )?;
                    let maximum = u32::try_from(
                        semantics["maximum"]
                            .as_u64()
                            .context("integer property maximum missing")?,
                    )?;
                    ensure!(
                        (minimum..=maximum).contains(&raw),
                        "{object_name}.{json_name} is outside catalog bounds"
                    );
                    raw
                }
                3 => {
                    let raw = l6_json_scalar(value, &format!("{object_name}.{json_name}"))?;
                    let semantics = &property["semantics"];
                    let minimum = semantics["physical_minimum"]
                        .as_f64()
                        .context("scalar property minimum missing")?
                        as f32;
                    let maximum = semantics["physical_maximum"]
                        .as_f64()
                        .context("scalar property maximum missing")?
                        as f32;
                    let gate_decay_zero =
                        model_name == "Gate" && json_name == "Decay" && raw == 0.0;
                    ensure!(
                        gate_decay_zero || (minimum..=maximum).contains(&raw),
                        "{object_name}.{json_name} is outside catalog bounds"
                    );
                    raw.to_bits()
                }
                _ => bail!("unsupported model property tag {tag}"),
            };
            let stored_name = format!("{json_name}State");
            let symbol = saved_symbol(&stored_name)?;
            properties.push(RawPresetRecord {
                offset: 0,
                end: 0,
                stored_key: symbol.stored_id,
                tag,
                payload_hex: hex_bytes(&bits.to_le_bytes()),
                raw_u32: Some(bits),
                property_symbol: Some(symbol),
                value_symbol: None,
            });
        }
        // serde_json's default map is key-sorted. The stock app enumerates the
        // JSON keys first and only then appends "State"; sorting after the
        // suffix would incorrectly place `gain.1State` before `gainState`.
        let mut count = count_record.clone();
        let property_count = u32::try_from(properties.len())?;
        count.raw_u32 = Some(property_count);
        count.payload_hex = hex_bytes(&property_count.to_le_bytes());
        let mut replacement = Vec::with_capacity(2 + properties.len());
        replacement.push(model_record);
        replacement.push(count);
        replacement.extend(properties);
        report.records.splice(start..end, replacement);
        rebase_raw_preset(report)
    };

    let group = |name: &str| -> Result<&Map<String, Value>> {
        l6_json_object(
            tone.get(name)
                .with_context(|| format!("tone group {name} is missing"))?,
            &format!("data.tone.{name}"),
        )
    };
    let required_bool = |group_name: &str, name: &str| -> Result<bool> {
        let group = group(group_name)?;
        l6_json_bool(
            group
                .get(name)
                .with_context(|| format!("data.tone.{group_name}.{name} is missing"))?,
            &format!("data.tone.{group_name}.{name}"),
        )
    };
    let required_scalar = |group_name: &str, name: &str| -> Result<f32> {
        let group = group(group_name)?;
        l6_json_scalar(
            group
                .get(name)
                .with_context(|| format!("data.tone.{group_name}.{name} is missing"))?,
            &format!("data.tone.{group_name}.{name}"),
        )
    };
    let required_integer = |group_name: &str, name: &str| -> Result<u32> {
        let group = group(group_name)?;
        u32::try_from(
            group
                .get(name)
                .and_then(Value::as_u64)
                .with_context(|| format!("data.tone.{group_name}.{name} must be an integer"))?,
        )
        .map_err(Into::into)
    };

    let flow_edits = [
        (
            "CabEnableState",
            u32::from(group("cab")?["@model"] != "@NoCabinet"),
        ),
        (
            "GateEnableState",
            u32::from(required_bool("gate", "@enabled")?),
        ),
        (
            "PostCompEnableState",
            u32::from(required_bool("compressor", "@enabled")?),
        ),
        (
            "PostEQEnableState",
            u32::from(required_bool("eq", "@enabled")?),
        ),
        (
            "WahEnableState",
            u32::from(required_bool("wah", "@enabled")?),
        ),
        (
            "VolumePedalEnableState",
            u32::from(required_bool("volume", "@enabled")?),
        ),
        (
            "FX1EnableState",
            u32::from(required_bool("fx1", "@enabled")?),
        ),
        (
            "FX2EnableState",
            u32::from(required_bool("fx2", "@enabled")?),
        ),
        (
            "FX3EnableState",
            u32::from(required_bool("fx3", "@enabled")?),
        ),
        (
            "FX4EnableState",
            u32::from(required_bool("reverb", "@enabled")?),
        ),
        (
            "VolumePostState",
            u32::from(required_bool("volume", "@post")?),
        ),
        ("FX1PostState", u32::from(required_bool("fx1", "@post")?)),
        ("FX2PostState", u32::from(required_bool("fx2", "@post")?)),
        ("FX3PostState", u32::from(required_bool("fx3", "@post")?)),
        ("FX4PostState", u32::from(required_bool("reverb", "@post")?)),
        ("FX1MixState", required_scalar("fx1", "@mix")?.to_bits()),
        ("FX2MixState", required_scalar("fx2", "@mix")?.to_bits()),
        ("FX3MixState", required_scalar("fx3", "@mix")?.to_bits()),
        ("FX4MixState", required_scalar("reverb", "@mix")?.to_bits()),
        ("FX1MixTypeState", required_integer("fx1", "@mixtype")?),
        ("FX2MixTypeState", required_integer("fx2", "@mixtype")?),
        ("FX3MixTypeState", required_integer("fx3", "@mixtype")?),
        (
            "ChannelVolumeState",
            required_scalar("amp", "@volume")?.to_bits(),
        ),
    ];
    for (property, bits) in flow_edits {
        edit_raw_property_bits(
            template,
            Some("GuitarProc"),
            Some("ToneMatchGuitarFlow"),
            property,
            bits,
        )?;
    }

    let regular = [
        ("gate", "Gate"),
        ("volume", "VolumePedal"),
        ("wah", "Wah"),
        ("fx1", "FX1"),
        ("fx2", "FX2"),
        ("fx3", "FX3"),
        ("reverb", "FX4"),
        ("amp", "Amp"),
        ("compressor", "PostComp"),
        ("eq", "PostEQ"),
    ];
    for (json_group, object_name) in regular {
        let parameters = group(json_group)?;
        let model = parameters
            .get("@model")
            .and_then(Value::as_str)
            .with_context(|| format!("data.tone.{json_group}.@model must be a string"))?;
        replace_model(template, object_name, model, parameters)?;
    }

    let cab = group("cab")?;
    let cab_model = cab
        .get("@model")
        .and_then(Value::as_str)
        .context("data.tone.cab.@model must be a string")?;
    if cab_model == "@NoCabinet" {
        // The stock app does not serialize a replacement StudioCab for this
        // sentinel. It disables CabEnable and selects the sole LiveCab
        // NoCab4x12 model, leaving the dormant studio selection untouched.
        replace_model(template, "LiveCab", "NoCab4x12", &Map::new())?;
    } else {
        let mic = u32::try_from(
            cab.get("@mic")
                .and_then(Value::as_u64)
                .context("data.tone.cab.@mic must be an integer")?,
        )?;
        let mic_suffix = match mic {
            0 => "57OnAxis",
            1 => "57OffAxis",
            2 => "421",
            3 => "U67",
            _ => bail!("data.tone.cab.@mic must be in 0..3"),
        };
        let studio_model = format!("{cab_model}{mic_suffix}");
        replace_model(template, "StudioCab", &studio_model, &Map::new())?;
        let live_model = tt_live_cab_for_studio(cab_model)?;
        replace_model(template, "LiveCab", &live_model, &Map::new())?;
    }
    let mut air = Map::new();
    air.insert(
        "Level".to_owned(),
        cab.get("Level")
            .cloned()
            .unwrap_or_else(|| Value::from(0.0)),
    );
    replace_model(template, "Air", "TNGAIRReflections", &air)?;

    let tempo = required_scalar("global", "@tempo")?;
    let import_name = import_name || import_metadata;
    if import_name {
        ensure!(
            !source_name.as_bytes().contains(&0),
            "preset name cannot contain NUL"
        );
        let name_index = metadata_record_index(template, 0, 4)?;
        let name_record = &mut template.records[name_index];
        let mut native_name = source_name.as_bytes().to_vec();
        native_name.push(0);
        name_record.payload_hex = hex_bytes(&native_name);
        name_record.raw_u32 = None;
    }

    if import_metadata {
        let source_tnid = data
            .get("meta")
            .and_then(Value::as_object)
            .and_then(|meta| meta.get("tnid"))
            .and_then(Value::as_u64)
            .context("data.meta.tnid must be an unsigned integer")?;
        for (key, bits) in [(1, source_tnid as u32), (2, (source_tnid >> 32) as u32)] {
            let index = metadata_record_index(template, key, 2)?;
            let record = &mut template.records[index];
            record.raw_u32 = Some(bits);
            record.payload_hex = hex_bytes(&bits.to_le_bytes());
            record.value_symbol = None;
        }

        let global = group("global")?;
        let tweak_group = global
            .get("@tweakgroup")
            .and_then(Value::as_str)
            .context("data.tone.global.@tweakgroup must be a string")?;
        let tweak_parameter = global
            .get("@tweakparam")
            .and_then(Value::as_str)
            .context("data.tone.global.@tweakparam must be a string")?;
        let (slot_name, parameter_name) = tt_tweak_target(tweak_group, tweak_parameter)?;
        for (key, symbol) in [
            (4, saved_symbol(slot_name)?),
            (5, saved_symbol(&parameter_name)?),
        ] {
            let index = metadata_record_index(template, key, 7)?;
            let record = &mut template.records[index];
            record.raw_u32 = Some(symbol.stored_id);
            record.payload_hex = hex_bytes(&symbol.stored_id.to_le_bytes());
            record.value_symbol = Some(symbol);
        }
    }

    let tempo_index = metadata_record_index(template, 3, 3)?;
    let tempo_record = &mut template.records[tempo_index];
    tempo_record.raw_u32 = Some(tempo.to_bits());
    tempo_record.payload_hex = hex_bytes(&tempo.to_bits().to_le_bytes());
    rebase_raw_preset(template)?;

    let native = encode_raw_preset(template)?;
    Ok(L6PresetImportSummary {
        source_device,
        source_name,
        metadata_name_imported: import_name,
        metadata_tnid_imported: import_metadata,
        metadata_tweak_imported: import_metadata,
        objects_rebuilt: 14,
        native_bytes: native.len().try_into()?,
        native_sha256: sha256_hex(&native),
    })
}

/// Apply named editor changes with bounds taken from the exact semantic
/// catalog. This produces native bytes offline but never authorizes replay.
pub fn apply_tone_patch(
    report: &mut RawPresetReport,
    patch_bytes: &[u8],
    semantic_catalog: &[u8],
) -> Result<u32> {
    ensure!(
        sha256_hex(semantic_catalog) == PROPERTY_SEMANTICS_V5_SHA256,
        "tone semantic catalog hash mismatch"
    );
    let catalog: serde_json::Value = serde_json::from_slice(semantic_catalog)?;
    ensure!(
        catalog["schema"] == "line6-tt-property-semantics-v5",
        "unexpected tone semantic catalog schema"
    );
    let patch: TonePatch = serde_json::from_slice(patch_bytes)?;
    ensure!(
        patch.schema == "line6-tt-tone-patch-v1",
        "unexpected tone patch schema"
    );
    ensure!(!patch.edits.is_empty(), "tone patch has no edits");
    ensure!(patch.edits.len() <= 128, "tone patch has too many edits");
    let models = catalog["models"]
        .as_array()
        .context("semantic catalog models missing")?;
    for edit in &patch.edits {
        ensure!(
            usize::from(edit.boolean.is_some())
                + usize::from(edit.scalar.is_some())
                + usize::from(edit.integer.is_some())
                == 1,
            "each tone edit requires exactly one boolean, scalar, or integer value"
        );
        let model = models
            .iter()
            .find(|item| item["name"] == edit.model)
            .with_context(|| format!("model {} is absent from semantic catalog", edit.model))?;
        let property_name = if edit.model == "Screamer" && edit.property == "State" {
            "CONTROL"
        } else {
            edit.property
                .strip_suffix("State")
                .unwrap_or(&edit.property)
        };
        let property = model["properties"]
            .as_array()
            .context("model properties missing")?
            .iter()
            .find(|item| item["name"] == property_name)
            .with_context(|| {
                format!(
                    "property {} is absent from model {}",
                    edit.property, edit.model
                )
            })?;
        let tag = property["value_tag"]
            .as_u64()
            .context("property tag missing")?;
        let (bits, integer_maximum) = if let Some(value) = edit.boolean {
            ensure!(tag == 1, "boolean edit targets a non-boolean property");
            (u32::from(value), 1)
        } else if let Some(value) = edit.scalar {
            ensure!(tag == 3, "scalar edit targets a non-scalar property");
            ensure!(value.is_finite(), "tone scalar must be finite");
            let semantics = &property["semantics"];
            let minimum = semantics["physical_minimum"]
                .as_f64()
                .context("scalar minimum missing")? as f32;
            let maximum = semantics["physical_maximum"]
                .as_f64()
                .context("scalar maximum missing")? as f32;
            let gate_decay_zero =
                edit.model == "Gate" && edit.property == "DecayState" && value == 0.0;
            ensure!(
                gate_decay_zero || (minimum..=maximum).contains(&value),
                "tone scalar is outside catalog physical bounds"
            );
            (value.to_bits(), 1)
        } else {
            let value = edit.integer.expect("exclusive integer checked");
            ensure!(tag == 2, "integer edit targets a non-integer property");
            let semantics = &property["semantics"];
            ensure!(
                semantics["write_authorized"].as_bool() == Some(true)
                    && semantics["preset_serialization_supported"].as_bool() == Some(true)
                    && semantics["labels_resolved"].as_bool() == Some(true),
                "integer property is outside the hash-pinned preset enum allowlist"
            );
            let minimum = semantics["minimum"]
                .as_u64()
                .context("integer minimum missing")?;
            let maximum = semantics["maximum"]
                .as_u64()
                .context("integer maximum missing")?;
            ensure!(
                minimum <= u64::from(value) && u64::from(value) <= maximum,
                "integer property is outside its catalog domain"
            );
            (value, u32::try_from(maximum)?)
        };
        edit_raw_property_bits_with_integer_max(
            report,
            Some(&edit.object),
            Some(&edit.model),
            &edit.property,
            bits,
            integer_maximum,
        )?;
    }
    Ok(patch.edits.len().try_into()?)
}

/// Replace one model selection and its complete property block with a block
/// copied from another independently validated preset using the same symbol
/// map. This supports known-good model switching without synthesizing defaults.
pub fn transplant_known_model(
    target: &mut RawPresetReport,
    donor: &RawPresetReport,
    object_name: &str,
    donor_model: &str,
) -> Result<(String, u32)> {
    ensure!(
        target.symbol_remapping_applied && donor.symbol_remapping_applied,
        "model transplant requires resolved symbol maps"
    );
    ensure!(
        target.nesting_validated && donor.nesting_validated,
        "model transplant requires validated structures"
    );
    ensure!(
        target.symbol_map_object_sha256 == donor.symbol_map_object_sha256,
        "target and donor symbol maps differ"
    );
    let resolve = |report: &RawPresetReport, stored: u32| -> Option<String> {
        report
            .records
            .iter()
            .filter_map(|record| record.value_symbol.as_ref())
            .find(|symbol| symbol.stored_id == stored)
            .map(|symbol| symbol.name.clone())
    };
    let find_object = |report: &RawPresetReport,
                       wanted_object: &str,
                       wanted_model: Option<&str>|
     -> Result<RawPresetObject> {
        let structure = report
            .structure
            .as_ref()
            .context("preset structure missing")?;
        let matches = structure
            .objects
            .iter()
            .filter(|object| {
                resolve(report, object.object_symbol_stored).as_deref() == Some(wanted_object)
                    && wanted_model.is_none_or(|model| {
                        object
                            .model_symbols_stored
                            .iter()
                            .any(|stored| resolve(report, *stored).as_deref() == Some(model))
                    })
            })
            .cloned()
            .collect::<Vec<_>>();
        ensure!(
            matches.len() == 1,
            "model transplant object selection is absent or ambiguous"
        );
        Ok(matches[0].clone())
    };
    let target_object = find_object(target, object_name, None)?;
    let donor_object = find_object(donor, object_name, Some(donor_model))?;
    ensure!(
        target_object.model_symbols_stored.len() == 1
            && donor_object.model_symbols_stored.len() == 1,
        "model transplant requires exactly one selected model"
    );
    let old_model = resolve(target, target_object.model_symbols_stored[0])
        .context("target model name missing")?;
    ensure!(
        old_model != donor_model,
        "donor model already selected in target"
    );
    let segment = |report: &RawPresetReport, object: &RawPresetObject| -> Result<(usize, usize)> {
        let model_symbol = object.model_symbols_stored[0];
        let matches = report
            .records
            .iter()
            .enumerate()
            .filter(|(_, record)| {
                record.stored_key == 0x8000_0005
                    && record.tag == 7
                    && record.raw_u32 == Some(model_symbol)
            })
            .map(|(index, _)| index)
            .collect::<Vec<_>>();
        ensure!(
            matches.len() == 1,
            "selected model record is absent or ambiguous"
        );
        let start = matches[0];
        let count = report
            .records
            .get(start + 1)
            .context("model property count missing")?;
        ensure!(
            count.stored_key == 0x8000_0006 && count.tag == 2,
            "model is not followed by a property count"
        );
        let property_count =
            usize::try_from(count.raw_u32.context("property count value missing")?)?;
        ensure!(
            property_count == object.property_record_offsets.len(),
            "model property count disagrees with structure"
        );
        let end = start
            .checked_add(2 + property_count)
            .context("model segment overflow")?;
        ensure!(
            end <= report.records.len(),
            "model segment exceeds record stream"
        );
        Ok((start, end))
    };
    let (target_start, target_end) = segment(target, &target_object)?;
    let (donor_start, donor_end) = segment(donor, &donor_object)?;
    let replacement = donor.records[donor_start..donor_end].to_vec();
    let property_count = donor_object.property_record_offsets.len().try_into()?;
    target.records.splice(target_start..target_end, replacement);
    let mut offset = 0_u32;
    for record in &mut target.records {
        let payload = decode_hex_payload(&record.payload_hex)?;
        let header = if matches!(record.tag, 4 | 6) {
            10_u32
        } else {
            6_u32
        };
        record.offset = offset;
        offset = offset
            .checked_add(header)
            .and_then(|value| value.checked_add(payload.len().try_into().ok()?))
            .context("rebased preset size overflow")?;
        record.end = offset;
    }
    target.bytes = offset;
    target.structure = None;
    target.nesting_validated = false;
    target.replay_authorized = false;
    validate_raw_preset_structure(target)?;
    Ok((old_model, property_count))
}

/// Build a replay-locked candidate that selects a catalog-valid model with no
/// saved overrides. Stock load order selects the model before applying the
/// following counted property block; live rollback testing is still required
/// before treating the resulting engine state as an accepted default preset.
pub fn select_catalog_model_without_overrides(
    target: &mut RawPresetReport,
    saved_map_bytes: &[u8],
    semantic_catalog: &[u8],
    object_name: &str,
    model_name: &str,
) -> Result<(String, u32)> {
    ensure!(
        target.symbol_remapping_applied && target.nesting_validated,
        "catalog model selection requires a resolved, validated preset"
    );
    ensure!(
        sha256_hex(semantic_catalog) == PROPERTY_SEMANTICS_V5_SHA256,
        "tone semantic catalog hash mismatch"
    );
    let semantic: serde_json::Value = serde_json::from_slice(semantic_catalog)?;
    let models = semantic["models"]
        .as_array()
        .context("semantic models missing")?;
    let model = models
        .iter()
        .find(|item| item["name"] == model_name)
        .with_context(|| format!("catalog model {model_name} is absent"))?;
    let model_index = model["model_index"]
        .as_u64()
        .context("catalog model index missing")?;
    let group = semantic["groups"]
        .as_array()
        .context("semantic groups missing")?
        .iter()
        .find(|item| item["name"] == object_name)
        .with_context(|| format!("object {object_name} has no matching catalog group"))?;
    ensure!(
        group["members"]
            .as_array()
            .context("catalog group members missing")?
            .iter()
            .any(|member| member.as_u64() == Some(model_index)),
        "requested model does not belong to the object's catalog group"
    );

    let saved_map: SavedSymbolMap = serde_json::from_slice(saved_map_bytes)?;
    ensure!(
        target.symbol_map_object_sha256.as_deref() == Some(&saved_map.object_sha256),
        "saved symbol map does not match target preset"
    );
    let entry = saved_map
        .entries
        .iter()
        .find(|entry| entry.name.as_deref() == Some(model_name))
        .with_context(|| format!("model {model_name} is absent from saved symbol map"))?;
    let runtime_id = entry.runtime_id.context("model symbol is unmapped")?;

    let structure = target
        .structure
        .as_ref()
        .context("preset structure missing")?;
    let resolve = |stored: u32| -> Option<String> {
        target
            .records
            .iter()
            .filter_map(|record| record.value_symbol.as_ref())
            .find(|symbol| symbol.stored_id == stored)
            .map(|symbol| symbol.name.clone())
    };
    let objects = structure
        .objects
        .iter()
        .filter(|object| resolve(object.object_symbol_stored).as_deref() == Some(object_name))
        .cloned()
        .collect::<Vec<_>>();
    ensure!(
        objects.len() == 1,
        "target object selection is absent or ambiguous"
    );
    let object = &objects[0];
    ensure!(
        object.model_symbols_stored.len() == 1,
        "target object does not have one model"
    );
    let old_model = resolve(object.model_symbols_stored[0]).context("old model name missing")?;
    ensure!(
        old_model != model_name,
        "requested model is already selected"
    );
    let matches = target
        .records
        .iter()
        .enumerate()
        .filter(|(_, record)| {
            record.stored_key == 0x8000_0005
                && record.tag == 7
                && record.raw_u32 == Some(object.model_symbols_stored[0])
        })
        .map(|(index, _)| index)
        .collect::<Vec<_>>();
    ensure!(
        matches.len() == 1,
        "target model record is absent or ambiguous"
    );
    let start = matches[0];
    let count_record = target
        .records
        .get(start + 1)
        .context("property count missing")?;
    ensure!(
        count_record.stored_key == 0x8000_0006 && count_record.tag == 2,
        "target model is not followed by property count"
    );
    let old_property_count = usize::try_from(
        count_record
            .raw_u32
            .context("property count value missing")?,
    )?;
    ensure!(
        old_property_count == object.property_record_offsets.len(),
        "target property count disagrees with structure"
    );
    let end = start
        .checked_add(2 + old_property_count)
        .context("model segment overflow")?;
    let mut model_record = target.records[start].clone();
    model_record.raw_u32 = Some(entry.stored_id);
    model_record.payload_hex = hex_bytes(&entry.stored_id.to_le_bytes());
    model_record.value_symbol = Some(ResolvedStoredSymbol {
        stored_id: entry.stored_id,
        runtime_id,
        name: model_name.to_owned(),
    });
    let mut empty_count = count_record.clone();
    empty_count.raw_u32 = Some(0);
    empty_count.payload_hex = hex_bytes(&0_u32.to_le_bytes());
    target
        .records
        .splice(start..end, [model_record, empty_count]);
    let mut offset = 0_u32;
    for record in &mut target.records {
        let payload = decode_hex_payload(&record.payload_hex)?;
        let header = if matches!(record.tag, 4 | 6) {
            10_u32
        } else {
            6_u32
        };
        record.offset = offset;
        offset = offset
            .checked_add(header)
            .and_then(|value| value.checked_add(payload.len().try_into().ok()?))
            .context("rebased preset size overflow")?;
        record.end = offset;
    }
    target.bytes = offset;
    target.structure = None;
    target.nesting_validated = false;
    target.replay_authorized = false;
    validate_raw_preset_structure(target)?;
    Ok((old_model, old_property_count.try_into()?))
}

pub fn validate_raw_preset_structure(report: &mut RawPresetReport) -> Result<()> {
    ensure!(
        !report.nesting_validated,
        "raw preset structure already validated"
    );
    ensure!(
        report.structure.is_none(),
        "raw preset structure already present"
    );
    let mut section_type = None;
    let mut section_open = false;
    let mut stack = Vec::<usize>::new();
    let mut objects = Vec::<RawPresetObject>::new();
    let mut metadata_record_offsets = Vec::new();
    let mut pending_properties = 0_u32;

    for record in &report.records {
        if pending_properties != 0 {
            ensure!(
                !stack.is_empty(),
                "property outside object at {}",
                record.offset
            );
            ensure!(
                record.stored_key < 0x8000_0000,
                "control record within property block at {}",
                record.offset
            );
            objects[*stack.last().expect("nonempty stack")]
                .property_record_offsets
                .push(record.offset);
            pending_properties -= 1;
            continue;
        }

        match record.stored_key {
            0x8000_0000 => {
                ensure!(
                    !section_open && stack.is_empty() && section_type.is_none() && record.tag == 2,
                    "invalid section type at {}",
                    record.offset
                );
                section_type = record.raw_u32;
            }
            0x8000_0001 => {
                ensure!(
                    !section_open && matches!(section_type, Some(1 | 2)) && record.tag == 2,
                    "invalid section start at {}",
                    record.offset
                );
                section_open = true;
            }
            0x8000_0002 => {
                ensure!(
                    section_open && stack.is_empty() && record.tag == 0,
                    "invalid section end at {}",
                    record.offset
                );
                section_open = false;
                section_type = None;
            }
            0x8000_0003 => {
                ensure!(
                    section_open && section_type == Some(1) && record.tag == 7,
                    "invalid object start at {}",
                    record.offset
                );
                ensure!(
                    stack.len() < 16,
                    "excessive object depth at {}",
                    record.offset
                );
                let index = objects.len();
                objects.push(RawPresetObject {
                    index: index as u32,
                    parent: stack.last().map(|value| *value as u32),
                    object_symbol_stored: record.raw_u32.expect("tag 7 has raw value"),
                    model_symbols_stored: Vec::new(),
                    property_record_offsets: Vec::new(),
                });
                stack.push(index);
            }
            0x8000_0004 => {
                ensure!(
                    !stack.is_empty() && record.tag == 0,
                    "unmatched object end at {}",
                    record.offset
                );
                stack.pop();
            }
            0x8000_0005 => {
                ensure!(
                    !stack.is_empty() && record.tag == 7,
                    "model outside object at {}",
                    record.offset
                );
                objects[*stack.last().expect("nonempty stack")]
                    .model_symbols_stored
                    .push(record.raw_u32.expect("tag 7 has raw value"));
            }
            0x8000_0006 => {
                ensure!(
                    !stack.is_empty() && record.tag == 2,
                    "property block outside object at {}",
                    record.offset
                );
                pending_properties = record.raw_u32.expect("tag 2 has raw value");
                ensure!(
                    pending_properties as usize <= report.records.len(),
                    "property count exceeds records at {}",
                    record.offset
                );
            }
            _ if record.stored_key < 0x8000_0000
                && section_open
                && section_type == Some(2)
                && stack.is_empty() =>
            {
                metadata_record_offsets.push(record.offset);
            }
            _ => bail!("unexpected hierarchy record at {}", record.offset),
        }
    }

    ensure!(pending_properties == 0, "unfinished property block");
    ensure!(stack.is_empty(), "unfinished object hierarchy");
    ensure!(
        !section_open && section_type.is_none(),
        "unfinished section"
    );
    report.structure = Some(RawPresetStructure {
        objects,
        metadata_record_offsets,
    });
    report.nesting_validated = true;
    Ok(())
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[repr(u32)]
pub enum AgentReadOperation {
    PresetInfo = 1,
    PresetFileChunk = 2,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct AgentReadRequest {
    pub transaction: u32,
    pub operation: AgentReadOperation,
    pub index: u32,
    pub offset: u32,
    pub length: u32,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct AgentReadResponse {
    pub transaction: u32,
    pub result: i32,
    pub total_length: u32,
    pub offset: u32,
    pub payload: Vec<u8>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct AgentUploadBegin {
    pub transaction: u32,
    pub index: u32,
    pub total_length: u32,
    pub payload_crc32: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct AgentUploadChunk<'a> {
    pub transaction: u32,
    pub offset: u32,
    pub payload: &'a [u8],
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[repr(u32)]
pub enum AgentBankOperation {
    Move = 1,
    Activate = 2,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct AgentBankRequest {
    pub transaction: u32,
    pub operation: AgentBankOperation,
    pub source: u32,
    pub destination: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct AgentBankResponse {
    pub transaction: u32,
    pub operation: AgentBankOperation,
    pub result: i32,
    pub selection: u32,
}

impl AgentBankRequest {
    pub fn encode(self) -> Result<[u8; 28]> {
        ensure!(self.transaction != 0, "bank transaction cannot be zero");
        ensure!(self.source < 100, "bank source exceeds TT bank");
        match self.operation {
            AgentBankOperation::Move => {
                ensure!(self.destination < 100, "bank destination exceeds TT bank")
            }
            AgentBankOperation::Activate => {
                ensure!(self.destination == 0, "activation destination must be zero")
            }
        }
        let mut out = [0_u8; 28];
        out[..4].copy_from_slice(b"LBMV");
        for (offset, value) in [
            (4, 1),
            (8, self.transaction),
            (12, self.operation as u32),
            (16, self.source),
            (20, self.destination),
        ] {
            out[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
        }
        let crc = crc32fast::hash(&out[..24]);
        out[24..].copy_from_slice(&crc.to_le_bytes());
        Ok(out)
    }
}

impl AgentBankResponse {
    pub fn decode(data: &[u8], request: AgentBankRequest) -> Result<Self> {
        ensure!(
            data.len() == 24 && &data[..4] == b"LBWO",
            "bank response ABI mismatch"
        );
        ensure!(
            u32::from_le_bytes(data[4..8].try_into().expect("fixed field")) == 1,
            "bank response version mismatch"
        );
        let transaction = u32::from_le_bytes(data[8..12].try_into().expect("fixed field"));
        ensure!(transaction == request.transaction, "stale bank transaction");
        let operation = u32::from_le_bytes(data[12..16].try_into().expect("fixed field"));
        ensure!(
            operation == request.operation as u32,
            "bank response operation mismatch"
        );
        let result = i32::from_le_bytes(data[16..20].try_into().expect("fixed field"));
        let selection = u32::from_le_bytes(data[20..24].try_into().expect("fixed field"));
        ensure!(selection < 100, "bank response selection exceeds TT bank");
        Ok(Self {
            transaction,
            operation: request.operation,
            result,
            selection,
        })
    }
}

impl AgentUploadBegin {
    pub fn encode(self) -> Result<[u8; 24]> {
        ensure!(self.transaction != 0, "upload transaction cannot be zero");
        ensure!(self.index < 100, "upload preset index exceeds TT bank");
        ensure!(
            (1..=4096).contains(&self.total_length),
            "upload size exceeds working-store object bound"
        );
        let mut out = [0_u8; 24];
        out[..4].copy_from_slice(b"LBBW");
        for (offset, value) in [
            (4, AGENT_UPLOAD_PROTOCOL_VERSION),
            (8, self.transaction),
            (12, self.index),
            (16, self.total_length),
        ] {
            out[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
        }
        out[20..24].copy_from_slice(&self.payload_crc32.to_le_bytes());
        Ok(out)
    }
}

impl AgentUploadChunk<'_> {
    pub fn encode(self) -> Result<Vec<u8>> {
        ensure!(self.transaction != 0, "upload transaction cannot be zero");
        ensure!(
            !self.payload.is_empty() && self.payload.len() <= AGENT_UPLOAD_CHUNK_BYTES,
            "upload chunk is outside mailbox bound"
        );
        ensure!(
            self.offset
                .checked_add(u32::try_from(self.payload.len())?)
                .is_some_and(|end| end <= 4096),
            "upload chunk extent exceeds working-store object bound"
        );
        let mut out = Vec::with_capacity(24 + self.payload.len());
        out.extend_from_slice(b"LBDC");
        out.extend_from_slice(&AGENT_UPLOAD_PROTOCOL_VERSION.to_le_bytes());
        out.extend_from_slice(&self.transaction.to_le_bytes());
        out.extend_from_slice(&self.offset.to_le_bytes());
        out.extend_from_slice(&u32::try_from(self.payload.len())?.to_le_bytes());
        out.extend_from_slice(self.payload);
        out.extend_from_slice(&crc32fast::hash(&out).to_le_bytes());
        ensure!(
            out.len() <= 64,
            "upload frame exceeds loader command-OUT bound"
        );
        Ok(out)
    }
}

impl AgentReadRequest {
    /// Fixed-size v14 OUT frame. Explicit offsets make retries idempotent.
    pub fn encode(self) -> Result<[u8; 32]> {
        ensure!(
            self.transaction != 0,
            "librarian transaction cannot be zero"
        );
        ensure!(self.index < 100, "librarian preset index exceeds TT bank");
        ensure!(
            self.length as usize <= AGENT_CHUNK_BYTES,
            "librarian chunk exceeds mailbox bound"
        );
        match self.operation {
            AgentReadOperation::PresetInfo => {
                ensure!(self.length > 0, "metadata chunk cannot be empty");
                ensure!(
                    self.offset
                        .checked_add(self.length)
                        .is_some_and(|end| end <= 24 + 68),
                    "metadata chunk extent exceeds response bound"
                );
            }
            AgentReadOperation::PresetFileChunk => {
                ensure!(self.length > 0, "preset chunk cannot be empty");
                ensure!(
                    self.offset
                        .checked_add(self.length)
                        .is_some_and(|end| end as usize <= MAX_PRESET_BYTES),
                    "preset chunk extent exceeds file bound"
                );
            }
        }
        let mut out = [0_u8; 32];
        out[..4].copy_from_slice(AGENT_REQUEST_MAGIC);
        for (offset, value) in [
            (4, AGENT_PROTOCOL_VERSION),
            (8, self.transaction),
            (12, self.operation as u32),
            (16, self.index),
            (20, self.offset),
            (24, self.length),
        ] {
            out[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
        }
        let crc = crc32fast::hash(&out[..28]);
        out[28..].copy_from_slice(&crc.to_le_bytes());
        Ok(out)
    }
}

impl AgentReadResponse {
    /// Decode the variable-size v14 IN frame and bind it to the requested
    /// transaction/offset. The response carries at most half an EP0 packet.
    pub fn decode(data: &[u8], request: AgentReadRequest) -> Result<Self> {
        ensure!(
            (32..=64).contains(&data.len()),
            "librarian response length is outside one EP0 packet"
        );
        ensure!(
            &data[..4] == AGENT_RESPONSE_MAGIC,
            "librarian response magic mismatch"
        );
        ensure!(
            u32::from_le_bytes(data[4..8].try_into().expect("fixed field"))
                == AGENT_PROTOCOL_VERSION,
            "librarian response version mismatch"
        );
        let transaction = u32::from_le_bytes(data[8..12].try_into().expect("fixed field"));
        ensure!(
            transaction == request.transaction,
            "stale librarian transaction"
        );
        let result = i32::from_le_bytes(data[12..16].try_into().expect("fixed field"));
        let total_length = u32::from_le_bytes(data[16..20].try_into().expect("fixed field"));
        ensure!(
            total_length as usize <= MAX_PRESET_BYTES,
            "librarian response total exceeds preset bound"
        );
        let offset = u32::from_le_bytes(data[20..24].try_into().expect("fixed field"));
        ensure!(
            offset == request.offset,
            "librarian response offset mismatch"
        );
        let payload_length =
            u32::from_le_bytes(data[24..28].try_into().expect("fixed field")) as usize;
        ensure!(
            payload_length <= AGENT_CHUNK_BYTES,
            "librarian payload exceeds chunk bound"
        );
        ensure!(
            data.len() == 32 + payload_length,
            "librarian response payload length mismatch"
        );
        let stored_crc = u32::from_le_bytes(data[data.len() - 4..].try_into().expect("fixed CRC"));
        ensure!(
            crc32fast::hash(&data[..data.len() - 4]) == stored_crc,
            "librarian response CRC mismatch"
        );
        if result == 0 {
            ensure!(
                offset
                    .checked_add(payload_length as u32)
                    .is_some_and(|end| end <= total_length),
                "librarian response extent exceeds total"
            );
        } else {
            ensure!(
                payload_length == 0,
                "failed librarian response carried data"
            );
        }
        Ok(Self {
            transaction,
            result,
            total_length,
            offset,
            payload: data[28..28 + payload_length].to_vec(),
        })
    }
}

fn sha256_hex(data: &[u8]) -> String {
    Sha256::digest(data)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect()
}

fn hex_bytes(data: &[u8]) -> String {
    data.iter().map(|byte| format!("{byte:02x}")).collect()
}

pub fn validate_bank_manifest(manifest: &BankManifest) -> Result<()> {
    ensure!(
        manifest.format == "line6-tt-bank-backup-v1",
        "unknown bank manifest format"
    );
    ensure!(
        manifest.product == "AMPLIFi TT",
        "bank backup is for a different product"
    );
    ensure!(manifest.preset_count > 0, "bank backup is empty");
    ensure!(
        manifest.preset_count <= 1024,
        "bank backup count exceeds bound"
    );
    ensure!(
        manifest.entries.len() == manifest.preset_count as usize,
        "bank manifest entry count mismatch"
    );
    let mut indices = BTreeSet::new();
    for entry in &manifest.entries {
        ensure!(
            entry.index < manifest.preset_count,
            "bank entry index is out of range"
        );
        ensure!(indices.insert(entry.index), "duplicate bank entry index");
        ensure!(
            entry.file == format!("preset-{:03}.json", entry.index),
            "bank entry filename is not canonical"
        );
        ensure!(entry.bytes > 0, "bank entry is empty");
        ensure!(
            entry.bytes as usize <= MAX_PRESET_BYTES,
            "bank entry exceeds size bound"
        );
        ensure!(
            entry.sha256.len() == 64
                && entry
                    .sha256
                    .bytes()
                    .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)),
            "bank entry SHA-256 is not lowercase hexadecimal"
        );
        ensure!(
            entry.hardware_name.len() <= 68,
            "hardware preset name exceeds bound"
        );
        ensure!(
            entry.json_name.len() <= 68,
            "JSON preset name exceeds bound"
        );
    }
    ensure!(
        indices.into_iter().eq(0..manifest.preset_count),
        "bank entries are not contiguous"
    );
    Ok(())
}

pub fn verify_bank_backup(directory: &Path) -> Result<VerifiedBank> {
    ensure!(directory.is_dir(), "bank backup path is not a directory");
    let manifest_path = directory.join("manifest.json");
    let manifest_bytes = fs::read(&manifest_path)
        .with_context(|| format!("read bank manifest {}", manifest_path.display()))?;
    ensure!(
        manifest_bytes.len() <= 1024 * 1024,
        "bank manifest exceeds one MiB"
    );
    let manifest: BankManifest =
        serde_json::from_slice(&manifest_bytes).context("parse bank backup manifest")?;
    validate_bank_manifest(&manifest)?;
    let mut total_bytes = 0_u64;
    for entry in &manifest.entries {
        let path = directory.join(&entry.file);
        let data = fs::read(&path).with_context(|| format!("read preset {}", path.display()))?;
        ensure!(
            data.len() == entry.bytes as usize,
            "preset {} byte count mismatch",
            entry.index
        );
        ensure!(
            sha256_hex(&data) == entry.sha256,
            "preset {} SHA-256 mismatch",
            entry.index
        );
        let summary =
            validate_preset(&data).with_context(|| format!("validate preset {}", entry.index))?;
        ensure!(
            summary.name == entry.json_name,
            "preset {} JSON name mismatch",
            entry.index
        );
        total_bytes = total_bytes
            .checked_add(data.len() as u64)
            .context("bank byte count overflow")?;
    }
    Ok(VerifiedBank {
        firmware_raw: manifest.firmware_raw,
        preset_count: manifest.preset_count,
        total_bytes,
    })
}

pub fn create_bank_backup(
    directory: &Path,
    firmware_raw: u32,
    presets: &[BankPreset<'_>],
) -> Result<BankManifest> {
    ensure!(!presets.is_empty(), "cannot create an empty bank backup");
    ensure!(presets.len() <= 1024, "bank backup count exceeds bound");
    fs::create_dir(directory).with_context(|| {
        format!(
            "create new bank backup directory {}; existing destinations are never reused",
            directory.display()
        )
    })?;

    let mut entries = Vec::with_capacity(presets.len());
    for (index, preset) in presets.iter().enumerate() {
        ensure!(
            preset.data.len() == preset.info.file_size as usize,
            "preset {index} size disagrees with hardware metadata"
        );
        let summary = validate_preset(preset.data)
            .with_context(|| format!("validate downloaded preset {index}"))?;
        let hardware_name = std::str::from_utf8(&preset.info.name)
            .with_context(|| format!("hardware name for preset {index} is not UTF-8"))?;
        ensure!(
            hardware_name.len() <= 68,
            "hardware preset name exceeds bound"
        );
        let file = format!("preset-{index:03}.json");
        let path = directory.join(&file);
        let mut output = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&path)
            .with_context(|| format!("create preset backup {}", path.display()))?;
        output.write_all(preset.data)?;
        output.sync_all()?;
        entries.push(BankEntry {
            index: u32::try_from(index).context("preset index overflow")?,
            file,
            bytes: u32::try_from(preset.data.len()).context("preset size overflow")?,
            sha256: sha256_hex(preset.data),
            hardware_name: hardware_name.to_owned(),
            json_name: summary.name,
            uuid: preset.info.uuid,
            checksum: preset.info.checksum,
        });
    }

    let manifest = BankManifest {
        format: "line6-tt-bank-backup-v1".to_owned(),
        product: "AMPLIFi TT".to_owned(),
        firmware_raw,
        preset_count: u32::try_from(presets.len()).context("preset count overflow")?,
        entries,
    };
    validate_bank_manifest(&manifest)?;
    let manifest_data = serde_json::to_vec_pretty(&manifest).context("serialize bank manifest")?;
    let manifest_path = directory.join("manifest.json");
    let mut output = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&manifest_path)
        .with_context(|| format!("create bank manifest {}", manifest_path.display()))?;
    output.write_all(&manifest_data)?;
    output.write_all(b"\n")?;
    output.sync_all()?;
    fs::File::open(directory)?.sync_all()?;
    Ok(manifest)
}

pub fn validate_raw_bank_manifest(manifest: &RawBankManifest) -> Result<()> {
    ensure!(
        manifest.format == "line6-tt-working-bank-v1",
        "unknown raw-bank manifest format"
    );
    ensure!(
        manifest.product == "AMPLIFi TT",
        "raw bank is for another product"
    );
    ensure!(
        manifest.entries.len() == 100,
        "raw bank must contain all 100 presets"
    );
    for (expected, entry) in manifest.entries.iter().enumerate() {
        ensure!(
            entry.index as usize == expected,
            "raw bank indices are not contiguous"
        );
        ensure!(
            entry.file == format!("preset-{expected:03}.bin"),
            "raw preset filename is not canonical"
        );
        ensure!(
            (1..=4096).contains(&entry.bytes),
            "raw preset size is outside store bounds"
        );
        ensure!(
            entry.sha256.len() == 64
                && entry
                    .sha256
                    .bytes()
                    .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)),
            "raw preset SHA-256 is not lowercase hexadecimal"
        );
        ensure!(
            entry.hardware_name.len() <= 68,
            "hardware preset name exceeds bound"
        );
    }
    Ok(())
}

pub fn verify_raw_bank_backup(directory: &Path) -> Result<VerifiedBank> {
    ensure!(
        directory.is_dir(),
        "raw-bank backup path is not a directory"
    );
    let path = directory.join("manifest.json");
    let bytes =
        fs::read(&path).with_context(|| format!("read raw-bank manifest {}", path.display()))?;
    ensure!(
        bytes.len() <= 1024 * 1024,
        "raw-bank manifest exceeds one MiB"
    );
    let manifest: RawBankManifest =
        serde_json::from_slice(&bytes).context("parse raw-bank manifest")?;
    validate_raw_bank_manifest(&manifest)?;
    let mut total_bytes = 0_u64;
    for entry in &manifest.entries {
        let path = directory.join(&entry.file);
        let data =
            fs::read(&path).with_context(|| format!("read raw preset {}", path.display()))?;
        ensure!(
            data.len() == entry.bytes as usize,
            "raw preset {} size mismatch",
            entry.index
        );
        ensure!(
            sha256_hex(&data) == entry.sha256,
            "raw preset {} SHA-256 mismatch",
            entry.index
        );
        total_bytes += data.len() as u64;
    }
    Ok(VerifiedBank {
        firmware_raw: manifest.firmware_raw,
        preset_count: 100,
        total_bytes,
    })
}

pub fn read_raw_bank_manifest(directory: &Path) -> Result<RawBankManifest> {
    verify_raw_bank_backup(directory)?;
    let path = directory.join("manifest.json");
    serde_json::from_slice(&fs::read(&path)?)
        .with_context(|| format!("parse raw-bank manifest {}", path.display()))
}

pub fn validate_upload_journal(journal: &UploadJournal) -> Result<()> {
    ensure!(
        journal.format == "line6-tt-upload-journal-v1",
        "unknown upload journal format"
    );
    ensure!(
        journal.product == "AMPLIFi TT",
        "upload journal is for another product"
    );
    ensure!(journal.index < 100, "upload journal index exceeds TT bank");
    ensure!(
        Path::new(&journal.backup_directory).is_absolute(),
        "upload journal backup path is not absolute"
    );
    ensure!(
        journal.original_file == format!("preset-{:03}.bin", journal.index),
        "upload journal original filename is not canonical"
    );
    for (label, digest) in [
        ("original", &journal.original_sha256),
        ("candidate", &journal.candidate_sha256),
    ] {
        ensure!(
            digest.len() == 64
                && digest
                    .bytes()
                    .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)),
            "upload journal {label} SHA-256 is not lowercase hexadecimal"
        );
    }
    ensure!(
        journal.original_sha256 != journal.candidate_sha256,
        "upload journal candidate equals original"
    );
    Ok(())
}

pub fn create_upload_journal(path: &Path, journal: &UploadJournal) -> Result<()> {
    validate_upload_journal(journal)?;
    let bytes = serde_json::to_vec_pretty(journal).context("serialize upload journal")?;
    let mut output = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .with_context(|| format!("create upload journal {}", path.display()))?;
    output.write_all(&bytes)?;
    output.write_all(b"\n")?;
    output.sync_all()?;
    if let Some(parent) = path
        .parent()
        .filter(|parent| !parent.as_os_str().is_empty())
    {
        fs::File::open(parent)?.sync_all()?;
    }
    Ok(())
}

pub fn read_upload_journal(path: &Path) -> Result<UploadJournal> {
    let bytes =
        fs::read(path).with_context(|| format!("read upload journal {}", path.display()))?;
    ensure!(bytes.len() <= 16 * 1024, "upload journal exceeds 16 KiB");
    let journal: UploadJournal = serde_json::from_slice(&bytes).context("parse upload journal")?;
    validate_upload_journal(&journal)?;
    let backup = Path::new(&journal.backup_directory);
    let manifest = read_raw_bank_manifest(backup)?;
    ensure!(
        manifest.firmware_raw == journal.firmware_raw,
        "journal firmware disagrees with backup"
    );
    let entry = &manifest.entries[journal.index as usize];
    ensure!(
        entry.file == journal.original_file && entry.sha256 == journal.original_sha256,
        "journal original disagrees with backup manifest"
    );
    ensure!(
        entry.uuid == journal.original_uuid
            && entry.firmware_checksum == journal.original_firmware_checksum,
        "journal original metadata disagrees with backup manifest"
    );
    Ok(journal)
}

pub fn update_upload_journal(path: &Path, journal: &UploadJournal) -> Result<()> {
    validate_upload_journal(journal)?;
    let parent = path
        .parent()
        .filter(|parent| !parent.as_os_str().is_empty())
        .unwrap_or_else(|| Path::new("."));
    let name = path
        .file_name()
        .context("upload journal has no filename")?
        .to_string_lossy();
    let temporary = parent.join(format!(".{name}.{}.tmp", std::process::id()));
    let bytes = serde_json::to_vec_pretty(journal).context("serialize upload journal")?;
    let mut output = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&temporary)
        .with_context(|| format!("create journal replacement {}", temporary.display()))?;
    output.write_all(&bytes)?;
    output.write_all(b"\n")?;
    output.sync_all()?;
    fs::rename(&temporary, path)?;
    fs::File::open(parent)?.sync_all()?;
    Ok(())
}

pub fn create_raw_bank_backup(
    directory: &Path,
    firmware_raw: u32,
    presets: &[RawBankPreset<'_>],
) -> Result<RawBankManifest> {
    ensure!(presets.len() == 100, "raw bank acquisition is incomplete");
    let mut entries = Vec::with_capacity(100);
    for (index, preset) in presets.iter().enumerate() {
        ensure!(
            preset.data.len() == preset.info.file_size as usize,
            "raw preset {index} size disagrees with metadata"
        );
        ensure!(
            (1..=4096).contains(&preset.data.len()),
            "raw preset {index} exceeds store bounds"
        );
        let hardware_name = std::str::from_utf8(&preset.info.name)
            .with_context(|| format!("raw preset {index} name is not UTF-8"))?;
        entries.push(RawBankEntry {
            index: index as u32,
            file: format!("preset-{index:03}.bin"),
            bytes: preset.data.len() as u32,
            sha256: sha256_hex(preset.data),
            hardware_name: hardware_name.to_owned(),
            uuid: preset.info.uuid,
            firmware_checksum: preset.info.checksum,
        });
    }
    let manifest = RawBankManifest {
        format: "line6-tt-working-bank-v1".to_owned(),
        product: "AMPLIFi TT".to_owned(),
        firmware_raw,
        entries,
    };
    validate_raw_bank_manifest(&manifest)?;
    ensure!(!directory.exists(), "raw-bank destination already exists");
    fs::create_dir(directory)
        .with_context(|| format!("create raw-bank directory {}", directory.display()))?;
    for (entry, preset) in manifest.entries.iter().zip(presets) {
        let path = directory.join(&entry.file);
        let mut output = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&path)?;
        output.write_all(preset.data)?;
        output.sync_all()?;
    }
    let bytes = serde_json::to_vec_pretty(&manifest).context("serialize raw-bank manifest")?;
    let path = directory.join("manifest.json");
    let mut output = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&path)?;
    output.write_all(&bytes)?;
    output.write_all(b"\n")?;
    output.sync_all()?;
    fs::File::open(directory)?.sync_all()?;
    verify_raw_bank_backup(directory)?;
    Ok(manifest)
}

fn object<'a>(value: &'a Value, field: &str) -> Result<&'a Map<String, Value>> {
    value
        .as_object()
        .with_context(|| format!("preset {field} must be an object"))
}

fn unsigned(value: &Value, field: &str) -> Result<u64> {
    value
        .as_u64()
        .with_context(|| format!("preset {field} must be an unsigned integer"))
}

pub fn validate_preset(data: &[u8]) -> Result<PresetSummary> {
    ensure!(!data.is_empty(), "preset file cannot be empty");
    ensure!(
        data.len() <= MAX_PRESET_BYTES,
        "preset file exceeds 65536 bytes"
    );
    ensure!(!data.contains(&0), "preset JSON contains a NUL byte");
    let root: Value = serde_json::from_slice(data).context("parse L6Preset JSON")?;
    let root = object(&root, "root")?;
    ensure!(
        root.get("schema").and_then(Value::as_str) == Some("L6Preset"),
        "preset schema is not L6Preset"
    );
    let format_version = unsigned(
        root.get("version").context("preset version missing")?,
        "version",
    )?;
    ensure!(
        format_version == 5,
        "unsupported L6Preset version {format_version}"
    );
    let payload = object(root.get("data").context("preset data missing")?, "data")?;
    let device = unsigned(
        payload.get("device").context("preset device missing")?,
        "device",
    )?;
    ensure!(
        device == TT_DEVICE_ID,
        "preset targets device 0x{device:08x}, not AMPLIFi TT"
    );
    let device_version = unsigned(
        payload
            .get("device_version")
            .context("preset device_version missing")?,
        "device_version",
    )?;
    let meta = object(payload.get("meta").context("preset meta missing")?, "meta")?;
    let name = meta
        .get("name")
        .and_then(Value::as_str)
        .context("preset meta.name must be a string")?;
    ensure!(name.len() <= 68, "preset name exceeds TT firmware limit");
    ensure!(
        !name.as_bytes().contains(&0),
        "preset name contains a NUL byte"
    );
    let tone = object(payload.get("tone").context("preset tone missing")?, "tone")?;
    for group in REQUIRED_TONE_GROUPS {
        let group_value = tone
            .get(group)
            .with_context(|| format!("preset tone group {group} missing"))?;
        let group_object = object(group_value, &format!("tone.{group}"))?;
        ensure!(
            !group_object.is_empty(),
            "preset tone group {group} is empty"
        );
    }
    ensure!(
        tone.keys()
            .all(|key| REQUIRED_TONE_GROUPS.contains(&key.as_str())),
        "preset contains an unknown tone group"
    );
    Ok(PresetSummary {
        format_version,
        device,
        device_version,
        name: name.to_owned(),
    })
}

pub fn request(command: Command, body: &[u8]) -> Result<Vec<u8>> {
    ensure!(
        body.len() <= MAX_PRESET_BYTES,
        "librarian request exceeds 65536 bytes"
    );
    let mut wire = Vec::with_capacity(8 + body.len());
    wire.extend_from_slice(&(command as u32).to_le_bytes());
    wire.extend_from_slice(&MESSAGE_TYPE_SYNC.to_le_bytes());
    wire.extend_from_slice(body);
    Ok(wire)
}

pub fn indexed(command: Command, index: u32) -> Result<Vec<u8>> {
    request(command, &index.to_le_bytes())
}

pub fn move_preset(from: u32, to: u32) -> Result<Vec<u8>> {
    let mut body = [0_u8; 8];
    body[..4].copy_from_slice(&from.to_le_bytes());
    body[4..].copy_from_slice(&to.to_le_bytes());
    request(Command::MovePreset, &body)
}

pub fn set_preset(index: u32, preset: &[u8]) -> Result<Upload<'_>> {
    ensure!(!preset.is_empty(), "preset file cannot be empty");
    ensure!(
        preset.len() <= MAX_PRESET_BYTES - 8,
        "preset file exceeds bounded upload size"
    );
    let size = u32::try_from(preset.len()).context("preset length does not fit u32")?;
    let mut body = Vec::with_capacity(8);
    body.extend_from_slice(&index.to_le_bytes());
    body.extend_from_slice(&size.to_le_bytes());
    Ok(Upload {
        request: request(Command::SetPresetFile, &body)?,
        payload: preset,
    })
}

pub fn scalar_response(data: &[u8], operation: &str) -> Result<u32> {
    ensure!(data.len() == 4, "{operation} response must be four bytes");
    Ok(u32::from_le_bytes(data.try_into().expect("checked length")))
}

pub fn result_scalar_response(data: &[u8], operation: &str) -> Result<u32> {
    ensure!(data.len() == 8, "{operation} response must be eight bytes");
    let result = u32::from_le_bytes(data[..4].try_into().expect("checked length"));
    ensure!(result == 0, "{operation} device result is 0x{result:08x}");
    Ok(u32::from_le_bytes(
        data[4..].try_into().expect("checked length"),
    ))
}

pub fn result_response(data: &[u8], operation: &str) -> Result<()> {
    ensure!(data.len() == 4, "{operation} response must be four bytes");
    let result = u32::from_le_bytes(data.try_into().expect("checked length"));
    ensure!(result == 0, "{operation} device result is 0x{result:08x}");
    Ok(())
}

pub fn result_uuid_response(data: &[u8], operation: &str) -> Result<u64> {
    ensure!(
        data.len() == 12,
        "{operation} response must be twelve bytes"
    );
    result_response(&data[..4], operation)?;
    Ok(u64::from_le_bytes(
        data[4..12].try_into().expect("checked length"),
    ))
}

pub fn result_name_response<'a>(data: &'a [u8], operation: &str) -> Result<&'a [u8]> {
    ensure!(
        data.len() >= 8,
        "{operation} response is shorter than its header"
    );
    result_response(&data[..4], operation)?;
    let length = usize::try_from(u32::from_le_bytes(
        data[4..8].try_into().expect("checked length"),
    ))
    .context("preset name length overflow")?;
    ensure!(
        length <= 68,
        "{operation} name exceeds firmware's 68-byte buffer"
    );
    ensure!(data.len() == 8 + length, "{operation} name length mismatch");
    Ok(&data[8..])
}

pub fn result_info_response(data: &[u8], operation: &str) -> Result<PresetInfo> {
    ensure!(
        data.len() >= 24,
        "{operation} response is shorter than its header"
    );
    result_response(&data[..4], operation)?;
    let uuid = u64::from_le_bytes(data[4..12].try_into().expect("checked length"));
    let checksum = u32::from_le_bytes(data[12..16].try_into().expect("checked length"));
    let file_size = u32::from_le_bytes(data[16..20].try_into().expect("checked length"));
    ensure!(
        usize::try_from(file_size).context("preset file size overflow")? <= MAX_PRESET_BYTES,
        "{operation} preset file exceeds bound"
    );
    let name_length = usize::try_from(u32::from_le_bytes(
        data[20..24].try_into().expect("checked length"),
    ))
    .context("preset name length overflow")?;
    ensure!(
        name_length <= 68,
        "{operation} name exceeds firmware's 68-byte buffer"
    );
    ensure!(
        data.len() == 24 + name_length,
        "{operation} name length mismatch"
    );
    Ok(PresetInfo {
        uuid,
        checksum,
        file_size,
        name: data[24..].to_vec(),
    })
}

pub fn result_blob_response<'a>(data: &'a [u8], operation: &str) -> Result<&'a [u8]> {
    ensure!(
        data.len() >= 4,
        "{operation} response is shorter than its result"
    );
    let result = u32::from_le_bytes(data[..4].try_into().expect("checked length"));
    ensure!(result == 0, "{operation} device result is 0x{result:08x}");
    ensure!(
        data.len() - 4 <= MAX_PRESET_BYTES,
        "{operation} response exceeds 65536 bytes"
    );
    Ok(&data[4..])
}

#[cfg(test)]
mod tests {
    use super::*;

    fn valid_preset(name: &str) -> Vec<u8> {
        let groups = REQUIRED_TONE_GROUPS
            .into_iter()
            .map(|group| format!(r#""{group}":{{"@model":"x"}}"#))
            .collect::<Vec<_>>()
            .join(",");
        format!(
            r#"{{"schema":"L6Preset","version":5,"data":{{"device":{},"device_version":7471224,"meta":{{"name":"{name}"}},"tone":{{{groups}}}}}}}"#,
            TT_DEVICE_ID
        )
        .into_bytes()
    }

    #[test]
    fn recovered_command_ids_are_exact_and_contiguous() {
        let commands = [
            Command::Version,
            Command::SymbolTableSize,
            Command::SymbolTable,
            Command::Handshake,
            Command::PresetCount,
            Command::PresetName,
            Command::PresetUuid,
            Command::PresetChecksum,
            Command::MovePreset,
            Command::PresetFileSize,
            Command::GetPresetFile,
            Command::SetPresetFile,
            Command::LoadHardwarePreset,
            Command::PresetInfo,
        ];
        assert_eq!(
            commands.map(|command| command as u32),
            [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]
        );
    }

    #[test]
    fn request_header_matches_native_do_command_common() {
        assert_eq!(
            indexed(Command::PresetName, 7).unwrap(),
            [6, 0, 0, 0, 1, 0, 0, 0, 7, 0, 0, 0]
        );
        assert_eq!(
            move_preset(2, 9).unwrap(),
            [9, 0, 0, 0, 1, 0, 0, 0, 2, 0, 0, 0, 9, 0, 0, 0]
        );
    }

    #[test]
    fn preset_upload_has_index_size_and_exact_bytes() {
        let upload = set_preset(3, &[0xaa, 0x55]).unwrap();
        assert_eq!(
            upload.request,
            [12, 0, 0, 0, 1, 0, 0, 0, 3, 0, 0, 0, 2, 0, 0, 0]
        );
        assert_eq!(upload.payload, &[0xaa, 0x55]);
        assert!(set_preset(0, &[]).is_err());
        assert!(set_preset(0, &vec![0; MAX_PRESET_BYTES]).is_err());
    }

    #[test]
    fn responses_require_exact_result_and_bounds() {
        assert_eq!(scalar_response(&5_u32.to_le_bytes(), "count").unwrap(), 5);
        assert_eq!(
            result_scalar_response(&[0, 0, 0, 0, 7, 0, 0, 0], "size").unwrap(),
            7
        );
        assert_eq!(
            result_blob_response(&[0, 0, 0, 0, 1, 2], "preset").unwrap(),
            &[1, 2]
        );
        assert!(result_scalar_response(&[1, 0, 0, 0, 0, 0, 0, 0], "size").is_err());
        assert!(result_blob_response(&[1, 0, 0, 0], "preset").is_err());
    }

    #[test]
    fn agent_read_frames_are_bounded_crc_checked_and_retry_safe() {
        let request = AgentReadRequest {
            transaction: 0x1122_3344,
            operation: AgentReadOperation::PresetFileChunk,
            index: 7,
            offset: 64,
            length: 3,
        };
        let encoded = request.encode().unwrap();
        assert_eq!(&encoded[..4], b"LBRQ");
        assert_eq!(
            u32::from_le_bytes(encoded[8..12].try_into().unwrap()),
            0x1122_3344
        );
        assert_eq!(u32::from_le_bytes(encoded[20..24].try_into().unwrap()), 64);
        assert_eq!(
            crc32fast::hash(&encoded[..28]),
            u32::from_le_bytes(encoded[28..].try_into().unwrap())
        );

        let payload = b"abc";
        let mut response = vec![0_u8; 32 + payload.len()];
        response[..4].copy_from_slice(b"LBRS");
        for (offset, value) in [
            (4, 1_u32),
            (8, request.transaction),
            (12, 0),
            (16, 100),
            (20, request.offset),
            (24, payload.len() as u32),
        ] {
            response[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
        }
        response[28..31].copy_from_slice(payload);
        let crc = crc32fast::hash(&response[..31]);
        response[31..].copy_from_slice(&crc.to_le_bytes());
        assert_eq!(
            AgentReadResponse::decode(&response, request).unwrap(),
            AgentReadResponse {
                transaction: request.transaction,
                result: 0,
                total_length: 100,
                offset: 64,
                payload: payload.to_vec(),
            }
        );

        let mut stale = response.clone();
        stale[8..12].copy_from_slice(&9_u32.to_le_bytes());
        let crc = crc32fast::hash(&stale[..31]);
        stale[31..].copy_from_slice(&crc.to_le_bytes());
        assert!(AgentReadResponse::decode(&stale, request).is_err());
        let mut corrupt = response;
        corrupt[28] ^= 1;
        assert!(AgentReadResponse::decode(&corrupt, request).is_err());

        assert!(
            AgentReadRequest {
                transaction: 0,
                ..request
            }
            .encode()
            .is_err()
        );
        assert!(
            AgentReadRequest {
                length: 33,
                ..request
            }
            .encode()
            .is_err()
        );
        assert!(
            AgentReadRequest {
                index: 100,
                ..request
            }
            .encode()
            .is_err()
        );
        assert!(
            AgentReadRequest {
                operation: AgentReadOperation::PresetInfo,
                length: 0,
                ..request
            }
            .encode()
            .is_err()
        );
    }

    #[test]
    fn agent_upload_frames_bind_transaction_extent_and_crc() {
        let begin = AgentUploadBegin {
            transaction: 0x1122_3344,
            index: 99,
            total_length: 1212,
            payload_crc32: 0xaabb_ccdd,
        }
        .encode()
        .unwrap();
        assert_eq!(&begin[..4], b"LBBW");
        assert_eq!(
            u32::from_le_bytes(begin[8..12].try_into().unwrap()),
            0x1122_3344
        );
        assert_eq!(u32::from_le_bytes(begin[12..16].try_into().unwrap()), 99);
        assert_eq!(u32::from_le_bytes(begin[16..20].try_into().unwrap()), 1212);
        assert_eq!(
            u32::from_le_bytes(begin[20..24].try_into().unwrap()),
            0xaabb_ccdd
        );

        let payload = [0x5a; AGENT_UPLOAD_CHUNK_BYTES];
        let chunk = AgentUploadChunk {
            transaction: 0x1122_3344,
            offset: 80,
            payload: &payload,
        }
        .encode()
        .unwrap();
        assert_eq!(chunk.len(), 64);
        assert_eq!(&chunk[..4], b"LBDC");
        assert_eq!(u32::from_le_bytes(chunk[12..16].try_into().unwrap()), 80);
        assert_eq!(u32::from_le_bytes(chunk[16..20].try_into().unwrap()), 40);
        assert_eq!(&chunk[20..60], &payload);
        assert_eq!(
            u32::from_le_bytes(chunk[60..].try_into().unwrap()),
            crc32fast::hash(&chunk[..60])
        );

        assert!(
            AgentUploadBegin {
                transaction: 0,
                index: 0,
                total_length: 1,
                payload_crc32: 0
            }
            .encode()
            .is_err()
        );
        assert!(
            AgentUploadBegin {
                transaction: 1,
                index: 100,
                total_length: 1,
                payload_crc32: 0
            }
            .encode()
            .is_err()
        );
        assert!(
            AgentUploadBegin {
                transaction: 1,
                index: 0,
                total_length: 4097,
                payload_crc32: 0
            }
            .encode()
            .is_err()
        );
        assert!(
            AgentUploadChunk {
                transaction: 1,
                offset: 0,
                payload: &[]
            }
            .encode()
            .is_err()
        );
        assert!(
            AgentUploadChunk {
                transaction: 1,
                offset: 4090,
                payload: &[0; 7]
            }
            .encode()
            .is_err()
        );
    }

    #[test]
    fn agent_bank_frames_bind_operation_and_transaction() {
        let request = AgentBankRequest {
            transaction: 0x1122_3344,
            operation: AgentBankOperation::Move,
            source: 7,
            destination: 42,
        };
        let frame = request.encode().unwrap();
        assert_eq!(&frame[..4], b"LBMV");
        assert_eq!(
            u32::from_le_bytes(frame[24..].try_into().unwrap()),
            crc32fast::hash(&frame[..24])
        );
        let mut response = b"LBWO".to_vec();
        response.extend_from_slice(&1_u32.to_le_bytes());
        response.extend_from_slice(&request.transaction.to_le_bytes());
        response.extend_from_slice(&(request.operation as u32).to_le_bytes());
        response.extend_from_slice(&0_i32.to_le_bytes());
        response.extend_from_slice(&42_u32.to_le_bytes());
        assert_eq!(
            AgentBankResponse::decode(&response, request)
                .unwrap()
                .selection,
            42
        );
        response[8] ^= 1;
        assert!(AgentBankResponse::decode(&response, request).is_err());
        assert!(
            AgentBankRequest {
                transaction: 1,
                operation: AgentBankOperation::Activate,
                source: 0,
                destination: 1,
            }
            .encode()
            .is_err()
        );
    }

    #[test]
    fn raw_property_editor_is_unique_fixed_width_and_type_preserving() {
        let mut data = Vec::new();
        data.extend_from_slice(&7_u32.to_le_bytes());
        data.extend_from_slice(&3_u16.to_le_bytes());
        data.extend_from_slice(&0.5_f32.to_bits().to_le_bytes());
        let mut report = decode_raw_preset(&data).unwrap();
        report.symbol_remapping_applied = true;
        report.nesting_validated = true;
        report.records[0].property_symbol = Some(ResolvedStoredSymbol {
            stored_id: 7,
            runtime_id: 9,
            name: "Drive".to_owned(),
        });
        report.records[0].value_symbol = Some(ResolvedStoredSymbol {
            stored_id: 9,
            runtime_id: 9,
            name: "Amp".to_owned(),
        });
        report.structure = Some(RawPresetStructure {
            objects: vec![RawPresetObject {
                index: 0,
                parent: None,
                object_symbol_stored: 9,
                model_symbols_stored: vec![9],
                property_record_offsets: vec![0],
            }],
            metadata_record_offsets: vec![],
        });
        assert_eq!(
            edit_raw_property_bits(
                &mut report,
                Some("Amp"),
                Some("Amp"),
                "Drive",
                0.25_f32.to_bits(),
            )
            .unwrap(),
            0.5_f32.to_bits()
        );
        let changed = encode_raw_preset(&report).unwrap();
        assert_eq!(&changed[6..10], &0.25_f32.to_bits().to_le_bytes());
        assert!(
            edit_raw_property_bits(&mut report, None, None, "Drive", f32::NAN.to_bits()).is_err()
        );
        report.records[0].tag = 2;
        assert!(edit_raw_property_bits(&mut report, None, None, "Drive", 1).is_ok());
        assert!(edit_raw_property_bits(&mut report, None, None, "Drive", 2).is_err());
        report.records[0].tag = 3;
        report.records.push(report.records[0].clone());
        assert!(edit_raw_property_bits(&mut report, None, None, "Drive", 0).is_err());
    }

    #[test]
    fn named_tone_patch_is_catalog_bounded_and_lossless() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let data = std::fs::read(root.join(
            "evidence/derived/firmware/phase10/live-20260907/36-v16-current-bank/preset-000.bin",
        ))
        .unwrap();
        let map = std::fs::read(
            root.join("evidence/derived/firmware/phase6/saved-preset-symbol-map.json"),
        )
        .unwrap();
        let catalog =
            std::fs::read(root.join("evidence/derived/firmware/phase6/firmware-261-symbols.bin"))
                .unwrap();
        let semantics = std::fs::read(
            root.join("evidence/derived/firmware/phase10/property-semantics-v5.json"),
        )
        .unwrap();
        let mut report = decode_raw_preset(&data).unwrap();
        apply_tt261_saved_symbol_map(&mut report, &map, &catalog).unwrap();
        validate_raw_preset_structure(&mut report).unwrap();
        let patch = br#"{"schema":"line6-tt-tone-patch-v1","edits":[{"object":"GuitarProc","model":"ToneMatchGuitarFlow","property":"ChannelVolumeState","boolean":null,"scalar":0.5}]}"#;
        assert_eq!(apply_tone_patch(&mut report, patch, &semantics).unwrap(), 1);
        let changed = encode_raw_preset(&report).unwrap();
        assert_ne!(changed, data);
        assert_eq!(
            tone_document(&report, &changed).unwrap().native_sha256,
            sha256_hex(&changed)
        );

        let outside = br#"{"schema":"line6-tt-tone-patch-v1","edits":[{"object":"GuitarProc","model":"ToneMatchGuitarFlow","property":"ChannelVolumeState","boolean":null,"scalar":2.0}]}"#;
        assert!(apply_tone_patch(&mut report, outside, &semantics).is_err());
        let enum_edit = br#"{"schema":"line6-tt-tone-patch-v1","edits":[{"object":"GuitarProc","model":"ToneMatchGuitarFlow","property":"FX1MixTypeState","boolean":null,"scalar":null,"integer":1}]}"#;
        assert_eq!(
            apply_tone_patch(&mut report, enum_edit, &semantics).unwrap(),
            1
        );
        let wet_enum = br#"{"schema":"line6-tt-tone-patch-v1","edits":[{"object":"GuitarProc","model":"ToneMatchGuitarFlow","property":"FX1MixTypeState","boolean":null,"scalar":null,"integer":2}]}"#;
        assert_eq!(
            apply_tone_patch(&mut report, wet_enum, &semantics).unwrap(),
            1
        );
        let sync_note = br#"{"schema":"line6-tt-tone-patch-v1","edits":[{"object":"FX3","model":"StereoDelay","property":"SyncSelectState","boolean":null,"scalar":null,"integer":14}]}"#;
        assert_eq!(
            apply_tone_patch(&mut report, sync_note, &semantics).unwrap(),
            1
        );
        let invalid_enum = br#"{"schema":"line6-tt-tone-patch-v1","edits":[{"object":"GuitarProc","model":"ToneMatchGuitarFlow","property":"FX1MixTypeState","boolean":null,"scalar":null,"integer":3}]}"#;
        assert!(apply_tone_patch(&mut report, invalid_enum, &semantics).is_err());
    }

    #[test]
    fn official_default_l6preset_serializes_byte_identically_to_native_slot() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let native = std::fs::read(root.join(
            "evidence/derived/firmware/phase10/live-20260907/41-v18-postmove-bank/preset-000.bin",
        ))
        .unwrap();
        let map = std::fs::read(
            root.join("evidence/derived/firmware/phase6/saved-preset-symbol-map.json"),
        )
        .unwrap();
        let catalog =
            std::fs::read(root.join("evidence/derived/firmware/phase6/firmware-261-symbols.bin"))
                .unwrap();
        let semantics = std::fs::read(
            root.join("evidence/derived/firmware/phase10/property-semantics-v5.json"),
        )
        .unwrap();
        let preset =
            std::fs::read(root.join("tests/fixtures/amplifi-default-preset.json")).unwrap();
        let mut report = decode_raw_preset(&native).unwrap();
        apply_tt261_saved_symbol_map(&mut report, &map, &catalog).unwrap();
        validate_raw_preset_structure(&mut report).unwrap();
        let summary =
            import_l6preset_tone(&mut report, &preset, &map, &semantics, false, false).unwrap();
        let rebuilt = encode_raw_preset(&report).unwrap();
        assert_eq!(rebuilt, native);
        assert_eq!(summary.source_device, TT_DEVICE_ID);
        assert_eq!(summary.source_name, "Fidelity Lead");
        assert!(!summary.metadata_name_imported);
        assert_eq!(summary.native_sha256, sha256_hex(&native));

        let mut renamed = decode_raw_preset(&native).unwrap();
        apply_tt261_saved_symbol_map(&mut renamed, &map, &catalog).unwrap();
        validate_raw_preset_structure(&mut renamed).unwrap();
        let summary =
            import_l6preset_tone(&mut renamed, &preset, &map, &semantics, true, false).unwrap();
        assert!(summary.metadata_name_imported);
        assert!(!summary.metadata_tnid_imported);
        assert!(!summary.metadata_tweak_imported);
        let renamed_native = encode_raw_preset(&renamed).unwrap();
        assert_eq!(renamed_native.len(), native.len() - 2);
        let decoded = decode_raw_preset(&renamed_native).unwrap();
        let original = decode_raw_preset(&native).unwrap();
        for (left, right) in decoded.records.iter().zip(&original.records) {
            if left.stored_key == 0 && left.tag == 4 {
                continue;
            }
            assert_eq!(left.stored_key, right.stored_key);
            assert_eq!(left.tag, right.tag);
            assert_eq!(left.payload_hex, right.payload_hex);
            assert_eq!(left.raw_u32, right.raw_u32);
        }
        let name = decoded
            .records
            .iter()
            .find(|record| record.stored_key == 0 && record.tag == 4)
            .unwrap();
        assert_eq!(
            decode_hex_payload(&name.payload_hex).unwrap(),
            b"Fidelity Lead\0"
        );
    }

    #[test]
    fn official_l6preset_imports_complete_tt_native_metadata() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let native = std::fs::read(root.join(
            "evidence/derived/firmware/phase10/live-20260907/41-v18-postmove-bank/preset-099.bin",
        ))
        .unwrap();
        let map = std::fs::read(
            root.join("evidence/derived/firmware/phase6/saved-preset-symbol-map.json"),
        )
        .unwrap();
        let catalog =
            std::fs::read(root.join("evidence/derived/firmware/phase6/firmware-261-symbols.bin"))
                .unwrap();
        let semantics = std::fs::read(
            root.join("evidence/derived/firmware/phase10/property-semantics-v5.json"),
        )
        .unwrap();
        let preset =
            std::fs::read(root.join("tests/fixtures/amplifi-demo-noamp-medium-hall.l6p")).unwrap();
        let mut report = decode_raw_preset(&native).unwrap();
        apply_tt261_saved_symbol_map(&mut report, &map, &catalog).unwrap();
        validate_raw_preset_structure(&mut report).unwrap();
        let summary =
            import_l6preset_tone(&mut report, &preset, &map, &semantics, false, true).unwrap();
        assert!(summary.metadata_name_imported);
        assert!(summary.metadata_tnid_imported);
        assert!(summary.metadata_tweak_imported);

        let encoded = encode_raw_preset(&report).unwrap();
        let mut decoded = decode_raw_preset(&encoded).unwrap();
        apply_tt261_saved_symbol_map(&mut decoded, &map, &catalog).unwrap();
        validate_raw_preset_structure(&mut decoded).unwrap();
        let metadata = &decoded.structure.as_ref().unwrap().metadata_record_offsets;
        let record = |key: u32, tag: u16| {
            decoded
                .records
                .iter()
                .find(|record| {
                    metadata.contains(&record.offset)
                        && record.stored_key == key
                        && record.tag == tag
                })
                .unwrap()
        };
        assert_eq!(
            decode_hex_payload(&record(0, 4).payload_hex).unwrap(),
            b"Clean: No Amp\0"
        );
        assert_eq!(record(1, 2).raw_u32, Some(2_143_764));
        assert_eq!(record(2, 2).raw_u32, Some(0));
        assert_eq!(record(3, 3).raw_u32, Some(103.806_f32.to_bits()));
        assert_eq!(
            record(4, 7).value_symbol.as_ref().unwrap().name,
            "GuitarProc"
        );
        assert_eq!(record(5, 7).value_symbol.as_ref().unwrap().name, "FX2Mix");
    }

    #[test]
    fn known_model_transplant_uses_complete_donor_block() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let bank = root.join("evidence/derived/firmware/phase10/live-20260907/36-v16-current-bank");
        let map = std::fs::read(
            root.join("evidence/derived/firmware/phase6/saved-preset-symbol-map.json"),
        )
        .unwrap();
        let catalog =
            std::fs::read(root.join("evidence/derived/firmware/phase6/firmware-261-symbols.bin"))
                .unwrap();
        let prepare = |path: &std::path::Path| {
            let mut report = decode_raw_preset(&std::fs::read(path).unwrap()).unwrap();
            apply_tt261_saved_symbol_map(&mut report, &map, &catalog).unwrap();
            validate_raw_preset_structure(&mut report).unwrap();
            report
        };
        let mut target = prepare(&bank.join("preset-000.bin"));
        let donor = prepare(&bank.join("preset-001.bin"));
        let (old, count) =
            transplant_known_model(&mut target, &donor, "FX1", "L6BoostPlusEQ").unwrap();
        assert_eq!(old, "Screamer");
        assert_eq!(count, 5);
        let encoded = encode_raw_preset(&target).unwrap();
        assert_eq!(
            decode_raw_preset(&encoded).unwrap().bytes as usize,
            encoded.len()
        );
        assert!(transplant_known_model(&mut target, &donor, "FX1", "L6BoostPlusEQ").is_err());
        assert!(transplant_known_model(&mut target, &donor, "FX1", "not-a-model").is_err());

        let semantics = std::fs::read(
            root.join("evidence/derived/firmware/phase10/property-semantics-v5.json"),
        )
        .unwrap();
        let mut catalog_target = prepare(&bank.join("preset-000.bin"));
        let (old, removed) = select_catalog_model_without_overrides(
            &mut catalog_target,
            &map,
            &semantics,
            "Amp",
            "ZenMaster",
        )
        .unwrap();
        assert_eq!(old, "BritGainJ800");
        assert_eq!(removed, 5);
        let encoded = encode_raw_preset(&catalog_target).unwrap();
        let document = tone_document(&catalog_target, &encoded).unwrap();
        let amp = document
            .objects
            .iter()
            .find(|object| object.object == "Amp")
            .unwrap();
        assert_eq!(amp.models, ["ZenMaster"]);
        assert!(amp.properties.is_empty());
        let mut wrong_group = prepare(&bank.join("preset-000.bin"));
        assert!(
            select_catalog_model_without_overrides(
                &mut wrong_group,
                &map,
                &semantics,
                "FX1",
                "ZenMaster"
            )
            .is_err()
        );
    }

    #[test]
    fn preset_metadata_responses_match_firmware_stack_layouts() {
        result_response(&[0, 0, 0, 0], "move").unwrap();
        assert!(result_response(&[1, 0, 0, 0], "move").is_err());

        let mut uuid = 0_u32.to_le_bytes().to_vec();
        uuid.extend_from_slice(&0x1122_3344_5566_7788_u64.to_le_bytes());
        assert_eq!(
            result_uuid_response(&uuid, "uuid").unwrap(),
            0x1122_3344_5566_7788
        );

        let name = [0, 0, 0, 0, 4, 0, 0, 0, b'T', b'e', b's', b't'];
        assert_eq!(result_name_response(&name, "name").unwrap(), b"Test");

        let mut info = 0_u32.to_le_bytes().to_vec();
        info.extend_from_slice(&0x1122_3344_5566_7788_u64.to_le_bytes());
        info.extend_from_slice(&0xaabb_ccdd_u32.to_le_bytes());
        info.extend_from_slice(&3817_u32.to_le_bytes());
        info.extend_from_slice(&4_u32.to_le_bytes());
        info.extend_from_slice(b"Test");
        assert_eq!(
            result_info_response(&info, "info").unwrap(),
            PresetInfo {
                uuid: 0x1122_3344_5566_7788,
                checksum: 0xaabb_ccdd,
                file_size: 3817,
                name: b"Test".to_vec(),
            }
        );

        let mut bad = info;
        bad[20..24].copy_from_slice(&69_u32.to_le_bytes());
        assert!(result_info_response(&bad, "info").is_err());
    }

    #[test]
    fn preset_validator_accepts_only_bounded_tt_schema() {
        let valid = valid_preset("Clean");
        let summary = validate_preset(&valid).unwrap();
        assert_eq!(summary.name, "Clean");
        assert_eq!(summary.device, TT_DEVICE_ID);

        assert!(validate_preset(b"{}").is_err());
        assert!(validate_preset(&[0; 12]).is_err());
        assert!(validate_preset(&vec![b' '; MAX_PRESET_BYTES + 1]).is_err());
        let valid = String::from_utf8(valid).unwrap();
        assert!(validate_preset(valid.replace("L6Preset", "Other").as_bytes()).is_err());
        assert!(validate_preset(valid.replace("2097154", "2097153").as_bytes()).is_err());
        assert!(validate_preset(valid.replace("\"wah\":", "\"unknown\":").as_bytes()).is_err());
    }

    #[test]
    fn bank_manifest_requires_canonical_complete_indices() {
        let entry = |index| BankEntry {
            index,
            file: format!("preset-{index:03}.json"),
            bytes: 100,
            sha256: "00".repeat(32),
            hardware_name: "Clean".to_owned(),
            json_name: "Clean".to_owned(),
            uuid: index as u64,
            checksum: index,
        };
        let manifest = BankManifest {
            format: "line6-tt-bank-backup-v1".to_owned(),
            product: "AMPLIFi TT".to_owned(),
            firmware_raw: 0x0261_0000,
            preset_count: 2,
            entries: vec![entry(0), entry(1)],
        };
        validate_bank_manifest(&manifest).unwrap();
        let mut duplicate = manifest.clone();
        duplicate.entries[1] = entry(0);
        assert!(validate_bank_manifest(&duplicate).is_err());
        let mut traversal = manifest.clone();
        traversal.entries[0].file = "../preset.json".to_owned();
        assert!(validate_bank_manifest(&traversal).is_err());
        let mut bad_hash = manifest;
        bad_hash.entries[0].sha256 = "AA".repeat(32);
        assert!(validate_bank_manifest(&bad_hash).is_err());
    }

    #[test]
    fn bank_writer_is_create_new_fsynced_and_self_verifying() {
        let unique = format!(
            "line6-tt-bank-test-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        );
        let directory = std::env::temp_dir().join(unique);
        let data = valid_preset("Clean");
        let info = PresetInfo {
            uuid: 0x1122,
            checksum: 0x3344,
            file_size: data.len() as u32,
            name: b"Clean".to_vec(),
        };
        let presets = [BankPreset {
            info: &info,
            data: &data,
        }];
        let manifest = create_bank_backup(&directory, 0x0261_0000, &presets).unwrap();
        assert_eq!(manifest.entries[0].sha256, sha256_hex(&data));
        assert_eq!(
            verify_bank_backup(&directory).unwrap(),
            VerifiedBank {
                firmware_raw: 0x0261_0000,
                preset_count: 1,
                total_bytes: data.len() as u64,
            }
        );
        assert!(create_bank_backup(&directory, 0x0261_0000, &presets).is_err());
        fs::remove_dir_all(&directory).unwrap();
    }

    #[test]
    fn raw_bank_backup_is_complete_separate_and_hash_verified() {
        let unique = format!(
            "line6-tt-raw-bank-test-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        );
        let directory = std::env::temp_dir().join(unique);
        let blobs = (0..100)
            .map(|index| vec![index as u8; index % 7 + 1])
            .collect::<Vec<_>>();
        let infos = blobs
            .iter()
            .enumerate()
            .map(|(index, data)| PresetInfo {
                uuid: index as u64,
                checksum: index as u32,
                file_size: data.len() as u32,
                name: format!("Preset {index}").into_bytes(),
            })
            .collect::<Vec<_>>();
        let presets = infos
            .iter()
            .zip(&blobs)
            .map(|(info, data)| RawBankPreset { info, data })
            .collect::<Vec<_>>();
        let manifest = create_raw_bank_backup(&directory, 0x0261_0000, &presets).unwrap();
        assert_eq!(manifest.format, "line6-tt-working-bank-v1");
        assert_eq!(manifest.entries.len(), 100);
        assert_eq!(
            verify_raw_bank_backup(&directory).unwrap(),
            VerifiedBank {
                firmware_raw: 0x0261_0000,
                preset_count: 100,
                total_bytes: blobs.iter().map(|data| data.len() as u64).sum(),
            }
        );
        let first = directory.join("preset-000.bin");
        fs::write(&first, b"corrupt").unwrap();
        assert!(verify_raw_bank_backup(&directory).is_err());
        fs::remove_dir_all(&directory).unwrap();
    }

    #[test]
    fn upload_journal_is_create_new_atomic_and_bound_to_backup() {
        let unique = format!(
            "line6-tt-journal-test-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        );
        let root = std::env::temp_dir().join(unique);
        let backup = root.join("backup");
        fs::create_dir(&root).unwrap();
        let blobs = (0..100)
            .map(|index| vec![index as u8; 1])
            .collect::<Vec<_>>();
        let infos = blobs
            .iter()
            .enumerate()
            .map(|(index, data)| PresetInfo {
                uuid: index as u64,
                checksum: index as u32,
                file_size: data.len() as u32,
                name: format!("Preset {index}").into_bytes(),
            })
            .collect::<Vec<_>>();
        let presets = infos
            .iter()
            .zip(&blobs)
            .map(|(info, data)| RawBankPreset { info, data })
            .collect::<Vec<_>>();
        let manifest = create_raw_bank_backup(&backup, 0x0261_0000, &presets).unwrap();
        let mut journal = UploadJournal {
            format: "line6-tt-upload-journal-v1".to_owned(),
            product: "AMPLIFi TT".to_owned(),
            firmware_raw: manifest.firmware_raw,
            index: 0,
            backup_directory: backup
                .canonicalize()
                .unwrap()
                .to_string_lossy()
                .into_owned(),
            original_file: manifest.entries[0].file.clone(),
            original_sha256: manifest.entries[0].sha256.clone(),
            original_uuid: manifest.entries[0].uuid,
            original_firmware_checksum: manifest.entries[0].firmware_checksum,
            candidate_sha256: "ab".repeat(32),
            state: UploadJournalState::Prepared,
        };
        let path = root.join("upload.json");
        create_upload_journal(&path, &journal).unwrap();
        assert!(create_upload_journal(&path, &journal).is_err());
        assert_eq!(read_upload_journal(&path).unwrap(), journal);
        journal.state = UploadJournalState::WriteStarted;
        update_upload_journal(&path, &journal).unwrap();
        assert_eq!(
            read_upload_journal(&path).unwrap().state,
            UploadJournalState::WriteStarted
        );
        fs::write(backup.join("preset-000.bin"), b"x").unwrap();
        assert!(read_upload_journal(&path).is_err());
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn raw_preset_decoder_is_bounded_and_fail_closed() {
        let mut data = Vec::new();
        data.extend_from_slice(&0x10_u32.to_le_bytes());
        data.extend_from_slice(&0_u16.to_le_bytes());
        data.extend_from_slice(&0x11_u32.to_le_bytes());
        data.extend_from_slice(&1_u16.to_le_bytes());
        data.extend_from_slice(&0xdead_beef_u32.to_le_bytes());
        data.extend_from_slice(&0x12_u32.to_le_bytes());
        data.extend_from_slice(&4_u16.to_le_bytes());
        data.extend_from_slice(&3_u32.to_le_bytes());
        data.extend_from_slice(b"abc");

        let report = decode_raw_preset(&data).unwrap();
        assert_eq!(report.bytes, 29);
        assert_eq!(report.records.len(), 3);
        assert_eq!(report.records[0].offset, 0);
        assert_eq!(report.records[0].end, 6);
        assert_eq!(report.records[0].payload_hex, "");
        assert_eq!(report.records[1].offset, 6);
        assert_eq!(report.records[1].end, 16);
        assert_eq!(report.records[1].raw_u32, Some(0xdead_beef));
        assert_eq!(report.records[1].payload_hex, "efbeadde");
        assert_eq!(report.records[2].offset, 16);
        assert_eq!(report.records[2].end, 29);
        assert_eq!(report.records[2].payload_hex, "616263");
        assert!(!report.symbol_remapping_applied);
        assert!(!report.nesting_validated);
        assert!(!report.replay_authorized);
        assert_eq!(encode_raw_preset(&report).unwrap(), data);

        let mut altered = report.clone();
        altered.records[1].raw_u32 = Some(0);
        assert!(encode_raw_preset(&altered).is_err());
        let mut discontinuous = report.clone();
        discontinuous.records[2].offset += 1;
        assert!(encode_raw_preset(&discontinuous).is_err());

        assert!(decode_raw_preset(&[]).is_err());
        assert!(decode_raw_preset(&vec![0; 4097]).is_err());
        assert!(decode_raw_preset(&[0; 5]).is_err());

        let mut unknown = 0_u32.to_le_bytes().to_vec();
        unknown.extend_from_slice(&5_u16.to_le_bytes());
        assert!(decode_raw_preset(&unknown).is_err());

        let mut missing_length = 0_u32.to_le_bytes().to_vec();
        missing_length.extend_from_slice(&4_u16.to_le_bytes());
        assert!(decode_raw_preset(&missing_length).is_err());

        let mut truncated_payload = 0_u32.to_le_bytes().to_vec();
        truncated_payload.extend_from_slice(&6_u16.to_le_bytes());
        truncated_payload.extend_from_slice(&2_u32.to_le_bytes());
        truncated_payload.push(1);
        assert!(decode_raw_preset(&truncated_payload).is_err());
    }

    #[test]
    fn raw_preset_structure_validator_reconstructs_only_proven_roles() {
        fn fixed(records: &mut Vec<u8>, key: u32, tag: u16, value: Option<u32>) {
            records.extend_from_slice(&key.to_le_bytes());
            records.extend_from_slice(&tag.to_le_bytes());
            if let Some(value) = value {
                records.extend_from_slice(&value.to_le_bytes());
            }
        }

        let mut data = Vec::new();
        fixed(&mut data, 0x8000_0000, 2, Some(1));
        fixed(&mut data, 0x8000_0001, 2, Some(0x4750_5444));
        fixed(&mut data, 0x8000_0003, 7, Some(10));
        fixed(&mut data, 0x8000_0005, 7, Some(11));
        fixed(&mut data, 0x8000_0006, 2, Some(1));
        let property_offset = data.len() as u32;
        fixed(&mut data, 12, 3, Some(0x3f80_0000));
        fixed(&mut data, 0x8000_0004, 0, None);
        fixed(&mut data, 0x8000_0002, 0, None);

        let mut report = decode_raw_preset(&data).unwrap();
        validate_raw_preset_structure(&mut report).unwrap();
        assert!(report.nesting_validated);
        assert!(!report.symbol_remapping_applied);
        assert!(!report.replay_authorized);
        let structure = report.structure.unwrap();
        assert_eq!(structure.metadata_record_offsets, Vec::<u32>::new());
        assert_eq!(structure.objects.len(), 1);
        assert_eq!(structure.objects[0].parent, None);
        assert_eq!(structure.objects[0].object_symbol_stored, 10);
        assert_eq!(structure.objects[0].model_symbols_stored, vec![11]);
        assert_eq!(
            structure.objects[0].property_record_offsets,
            vec![property_offset]
        );

        let mut unfinished = decode_raw_preset(&data[..data.len() - 6]).unwrap();
        assert!(validate_raw_preset_structure(&mut unfinished).is_err());

        let mut property_control = data.clone();
        let offset = property_offset as usize;
        property_control[offset..offset + 4].copy_from_slice(&0x8000_0004_u32.to_le_bytes());
        let mut property_control = decode_raw_preset(&property_control).unwrap();
        assert!(validate_raw_preset_structure(&mut property_control).is_err());
    }

    #[test]
    fn saved_symbol_map_is_hash_bound_complete_and_role_aware() {
        fn fixed(records: &mut Vec<u8>, key: u32, tag: u16, value: Option<u32>) {
            records.extend_from_slice(&key.to_le_bytes());
            records.extend_from_slice(&tag.to_le_bytes());
            if let Some(value) = value {
                records.extend_from_slice(&value.to_le_bytes());
            }
        }

        let mut data = Vec::new();
        fixed(&mut data, 0x8000_0000, 2, Some(1));
        fixed(&mut data, 0x8000_0001, 2, Some(0x4750_5444));
        fixed(&mut data, 0x8000_0003, 7, Some(10));
        fixed(&mut data, 0x8000_0005, 7, Some(11));
        fixed(&mut data, 0x8000_0006, 2, Some(1));
        fixed(&mut data, 12, 3, Some(0x3f80_0000));
        fixed(&mut data, 0x8000_0004, 0, None);
        fixed(&mut data, 0x8000_0002, 0, None);

        let map =
            include_bytes!("../evidence/derived/firmware/phase6/saved-preset-symbol-map.json");
        let catalog =
            include_bytes!("../evidence/derived/firmware/phase6/firmware-261-symbols.bin");
        let mut report = decode_raw_preset(&data).unwrap();
        apply_tt261_saved_symbol_map(&mut report, map, catalog).unwrap();
        assert!(report.symbol_remapping_applied);
        assert_eq!(
            report.symbol_map_object_sha256.as_deref(),
            Some(TT261_SAVED_SYMBOL_OBJECT_SHA256)
        );
        assert_eq!(
            report.records[2].value_symbol.as_ref().unwrap().name,
            "Level"
        );
        assert_eq!(
            report.records[3].value_symbol.as_ref().unwrap().name,
            "ZenMaster"
        );
        assert_eq!(
            report.records[5].property_symbol.as_ref().unwrap().name,
            "BassState"
        );
        assert!(!report.replay_authorized);
        validate_raw_preset_structure(&mut report).unwrap();

        let mut corrupt_catalog = catalog.to_vec();
        corrupt_catalog[8] ^= 1;
        let mut report = decode_raw_preset(&data).unwrap();
        assert!(apply_tt261_saved_symbol_map(&mut report, map, &corrupt_catalog).is_err());

        let mut corrupt_map: serde_json::Value = serde_json::from_slice(map).unwrap();
        corrupt_map["entries"][10]["name"] = serde_json::json!("WrongName");
        let corrupt_map = serde_json::to_vec(&corrupt_map).unwrap();
        let mut report = decode_raw_preset(&data).unwrap();
        assert!(apply_tt261_saved_symbol_map(&mut report, &corrupt_map, catalog).is_err());
    }
}
