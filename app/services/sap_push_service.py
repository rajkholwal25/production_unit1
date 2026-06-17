from ..utils.thickness import parse_thickness, thickness_display
from .sap_client import SapServiceLayerClient
from .unit1_item_naming import resolve_fg_display_name, unit1_process_item_description
from .warehouse_mapping import WarehouseMappingService

UOM_CODE_KGS = 'KGS'


def sap_item_uom_fields(config, *, include_purchasing: bool = True):
    """
    Manual UoM (-1). SAP UI shows names via InventoryUOM / SalesUnit / PurchaseUnit (not SalUnitMsr).

    FG items omit purchasing UoM — finished goods are not purchased.
    """
    kgs = (config.get('SAP_UOM_CODE') or UOM_CODE_KGS).strip().upper()
    pack_code = (config.get('SAP_PACK_UOM_CODE') or 'Role').strip()
    group = int(config.get('SAP_UOM_GROUP_ENTRY', -1))
    kgs_entry = int(config.get('SAP_UOM_KGS_ENTRY', 1))
    ium = [
        {'UoMType': 'iutInventory', 'UoMEntry': kgs_entry},
        {'UoMType': 'iutSales', 'UoMEntry': kgs_entry},
    ]
    out = {
        'UoMGroupEntry': group,
        'InventoryUoMEntry': -1 if group == -1 else kgs_entry,
        'InventoryUOM': kgs,
        'SalesUnit': kgs,
        'SalesPackagingUnit': pack_code,
        'ItemUnitOfMeasurementCollection': ium,
    }
    if include_purchasing:
        out['PurchaseUnit'] = kgs
        out['PurchasePackagingUnit'] = pack_code
        ium.append({'UoMType': 'iutPurchasing', 'UoMEntry': kgs_entry})
    return out


def resolve_sap_chapter_id(config, client) -> int:
    """
    HSN on Item Master = ChapterID (AbsEntry in IndiaHsn / OCHP).
    Default HSN 3921.90.94 → AbsEntry 72 (resolved from SAP if possible).
    """
    if config.get('SAP_CHAPTER_ID') not in (None, ''):
        return int(config['SAP_CHAPTER_ID'])
    hsn_code = (config.get('SAP_HSN_CODE') or '3921.90.94').strip()
    if client and hsn_code:
        esc = str(hsn_code).replace("'", "''")
        hsn_path = '/IndiaHsn' if type(client).__name__ == 'SAPClient' else '/b1s/v1/IndiaHsn'
        data = client.get(f"{hsn_path}?$filter=ChapterID eq '{esc}'&$top=1")
        rows = (data or {}).get('value') or []
        if rows:
            return int(rows[0]['AbsEntry'])
    return 72


def sap_item_tax_fields(config, *, chapter_id: int = None):
    rate = config.get('SAP_ITEM_TAX_RATE', 18)
    fields = {
        'U_TaxRate': int(rate) if rate is not None else 18,
        'GSTRelevnt': 'tYES',
        'GSTTaxCategory': config.get('SAP_GST_TAX_CATEGORY', 'gtc_Regular'),
        'TaxType': 'tt_Yes',
    }
    if chapter_id is not None and int(chapter_id) >= 0:
        fields['ChapterID'] = int(chapter_id)
    return fields


def resolve_is_fg(item_code: str, fg_code: str, process_items) -> bool:
    """FG code is always finished goods; everything else in the BOM set is raw material."""
    if fg_code and item_code == fg_code:
        return True
    if process_items and item_code in process_items:
        return False
    return item_code == fg_code


def sap_fg_items_group(config) -> int:
    return int(config.get('SAP_FG_ITEMS_GROUP', 100))


def sap_component_items_group(config) -> int:
    return int(config.get('SAP_COMPONENT_ITEMS_GROUP', 115))


def sap_process_items_group(config) -> int:
    """BOM routing / process output items (e.g. ``…-MET``, ``…-EMB``) — same as component group (115)."""
    return sap_component_items_group(config)


def is_process_routing_item_code(item_code: str, base_fg_code: str | None = None) -> bool:
    """True for ``FG-…-EMB`` style codes; false for the FG base code itself."""
    code = (item_code or '').strip().upper()
    base = (base_fg_code or '').strip().upper()
    if not code:
        return False
    if base and code == base:
        return False
    if base and code.startswith(base + '-'):
        return True
    return code.count('-') >= 4


def _sap_row_value(row: dict, field: str):
    if not row:
        return None
    if field in row and row[field] not in (None, ''):
        return row[field]
    alt = field[0].lower() + field[1:] if field else field
    if alt in row and row[alt] not in (None, ''):
        return row[alt]
    return None


def tax_and_pricing_from_fg_row(
    config,
    fg_item_row: dict | None,
    *,
    chapter_id: int | None = None,
) -> dict:
    """Copy only HSN / GST / pricing from the FG item row; fallback to ``.env``."""
    out: dict = {'PricingUnit': int(config.get('SAP_PRICING_UNIT', -1))}
    if fg_item_row:
        chapter = _sap_row_value(fg_item_row, 'ChapterID')
        if chapter is not None:
            try:
                out['ChapterID'] = int(chapter)
            except (TypeError, ValueError):
                pass
        tax_rate = _sap_row_value(fg_item_row, 'U_TaxRate')
        if tax_rate is not None:
            try:
                out['U_TaxRate'] = int(tax_rate)
            except (TypeError, ValueError):
                out['U_TaxRate'] = tax_rate
        gst_cat = _sap_row_value(fg_item_row, 'GSTTaxCategory')
        if gst_cat:
            out['GSTTaxCategory'] = str(gst_cat)
        gst_rel = _sap_row_value(fg_item_row, 'GSTRelevnt')
        if gst_rel:
            out['GSTRelevnt'] = str(gst_rel)
        tax_type = _sap_row_value(fg_item_row, 'TaxType')
        if tax_type:
            out['TaxType'] = str(tax_type)
    if 'ChapterID' not in out:
        out.update(sap_item_tax_fields(config, chapter_id=chapter_id))
    else:
        out.setdefault('GSTRelevnt', 'tYES')
        out.setdefault('TaxType', 'tt_Yes')
        out.setdefault('GSTTaxCategory', config.get('SAP_GST_TAX_CATEGORY', 'gtc_Regular'))
        out.setdefault('U_TaxRate', int(config.get('SAP_ITEM_TAX_RATE', 18)))
    return out


def sap_material_type_for_group(config, items_group_code: int) -> str:
    """
    Material Type API value for Item Group. When SAP_MATERIAL_TYPE_INVERT_UI is true,
    group 100 uses mt_RawMaterial so the SAP desktop shows "Finished Goods", etc.
    """
    if int(items_group_code) == sap_fg_items_group(config):
        return config.get('SAP_MATERIAL_TYPE_FG', 'mt_FinishedGoods')
    if int(items_group_code) == sap_process_items_group(config):
        return config.get('SAP_MATERIAL_TYPE_COMPONENT', 'mt_RawMaterial')
    if int(items_group_code) == sap_component_items_group(config):
        return config.get('SAP_MATERIAL_TYPE_COMPONENT', 'mt_RawMaterial')
    return config.get('SAP_MATERIAL_TYPE_COMPONENT', 'mt_RawMaterial')


def sap_material_type(config, *, is_fg: bool) -> str:
    """FG → Finished Goods; process components → Raw Material (SAP General tab)."""
    group = sap_fg_items_group(config) if is_fg else sap_component_items_group(config)
    return sap_material_type_for_group(config, group)


def sap_material_type_label(material_type: str) -> str:
    if material_type == 'mt_FinishedGoods':
        return 'Finished Goods'
    if material_type == 'mt_RawMaterial':
        return 'Raw Material'
    return material_type


def sap_ui_material_type_label(material_type: str, config) -> str:
    """Label as shown on SAP Item Master General tab (may differ from API enum name)."""
    label = sap_material_type_label(material_type)
    if config and config.get('SAP_MATERIAL_TYPE_INVERT_UI'):
        if label == 'Finished Goods':
            return 'Raw Material'
        if label == 'Raw Material':
            return 'Finished Goods'
    return label


def sap_item_master_fields(
    config, *, is_fg: bool = None, items_group_code: int = None, chapter_id: int = None,
    include_purchasing: bool = None,
):
    if items_group_code is None:
        items_group_code = sap_fg_items_group(config) if is_fg else sap_component_items_group(config)
    if include_purchasing is None:
        include_purchasing = not bool(is_fg)
    material_type = sap_material_type_for_group(config, items_group_code)
    return {
        'MaterialType': material_type,
        'PricingUnit': int(config.get('SAP_PRICING_UNIT', -1)),
        **sap_item_uom_fields(config, include_purchasing=include_purchasing),
        **sap_item_tax_fields(config, chapter_id=chapter_id),
    }


def build_sap_item_create_payload(
    config,
    *,
    item_code: str,
    item_name: str,
    items_group_code: int,
    is_fg: bool = False,
    chapter_id: int | None = None,
    manufacturer: int = -1,
    warehouse: str | None = None,
) -> dict:
    """POST /Items body for FG and BOM component rows (Unit 1 rules)."""
    payload = {
        'ItemCode': (item_code or '')[:50],
        'ItemName': ((item_name or item_code) or '')[:100],
        'ItemsGroupCode': int(items_group_code),
        'InventoryItem': 'tYES',
        'SalesItem': 'tYES' if is_fg else 'tNO',
        'PurchaseItem': 'tNO',
        'ProcurementMethod': 'bom_Make',
        'PlanningSystem': 'bop_None',
        'ManageBatchNumbers': 'tYES',
        'ManageSerialNumbers': 'tNO',
        'CostAccountingMethod': 'bis_FIFO',
        'Manufacturer': manufacturer,
        **sap_item_master_fields(
            config,
            is_fg=is_fg,
            items_group_code=items_group_code,
            chapter_id=chapter_id,
        ),
    }
    if warehouse:
        payload['ItemWarehouseInfoCollection'] = [{'WarehouseCode': warehouse}]
    return payload


def build_sap_process_component_payload(
    config,
    *,
    item_code: str,
    item_name: str,
    chapter_id: int | None = None,
    manufacturer: int = -1,
    fg_item_row: dict | None = None,
    warehouse: str | None = None,
) -> dict:
    """POST /Items for BOM process outputs (group 115). Tax/pricing copied from FG only."""
    group = sap_process_items_group(config)
    material_type = sap_material_type_for_group(config, group)
    payload = {
        'ItemCode': (item_code or '')[:50],
        'ItemName': ((item_name or item_code) or '')[:100],
        'ItemsGroupCode': group,
        'MaterialType': material_type,
        'InventoryItem': 'tYES',
        'SalesItem': 'tNO',
        'PurchaseItem': 'tNO',
        'ProcurementMethod': 'bom_Make',
        'PlanningSystem': 'bop_None',
        'ManageBatchNumbers': 'tYES',
        'ManageSerialNumbers': 'tNO',
        'CostAccountingMethod': 'bis_FIFO',
        'Manufacturer': manufacturer,
        **sap_item_uom_fields(config, include_purchasing=True),
        **tax_and_pricing_from_fg_row(config, fg_item_row, chapter_id=chapter_id),
    }
    if warehouse:
        payload['ItemWarehouseInfoCollection'] = [{'WarehouseCode': warehouse}]
    return payload


def sap_process_component_sync_patch_fields(
    config,
    *,
    chapter_id: int | None = None,
    fg_item_row: dict | None = None,
) -> dict:
    """PATCH existing process routing items — group 115 + FG tax/pricing only."""
    group = sap_process_items_group(config)
    return {
        'ItemsGroupCode': group,
        'MaterialType': sap_material_type_for_group(config, group),
        'SalesItem': 'tNO',
        'PurchaseItem': 'tNO',
        'PlanningSystem': 'bop_None',
        'CostAccountingMethod': 'bis_FIFO',
        **tax_and_pricing_from_fg_row(config, fg_item_row, chapter_id=chapter_id),
    }


def sap_item_sync_patch_fields(
    config, *, items_group_code: int, is_fg: bool = False, chapter_id: int | None = None,
) -> dict:
    """PATCH fields applied when an item already exists in SAP."""
    return {
        'ItemsGroupCode': int(items_group_code),
        'PurchaseItem': 'tNO',
        'PlanningSystem': 'bop_None',
        'CostAccountingMethod': 'bis_FIFO',
        **sap_item_master_fields(
            config,
            is_fg=is_fg,
            items_group_code=items_group_code,
            chapter_id=chapter_id,
        ),
    }


def sap_uom_preview_meta(config, chapter_id=None):
    uom = sap_item_uom_fields(config)
    tax = sap_item_tax_fields(config, chapter_id=chapter_id)
    code = (config.get('SAP_UOM_CODE') or UOM_CODE_KGS).strip().upper()
    pack = config.get('SAP_PACK_UOM_CODE', 'Role')
    hsn = config.get('SAP_HSN_CODE', '3921.90.94')
    return {
        'code': code,
        'fields': {**uom, **tax},
        'note': (
            f'Manual UoM (group {uom["UoMGroupEntry"]}): inventory/sales/purchase = {code}, '
            f'packaging = {pack}. FG = Finished Goods, components = Raw Material. '
            f'HSN {hsn} (ChapterID {tax.get("ChapterID", "—")}), '
            f'Tax category {tax["GSTTaxCategory"]}, rate {tax["U_TaxRate"]}%. '
            f'Pricing: primary currency.'
        ),
    }


def _enrich_process_item_names(payload: dict) -> None:
    """Ensure component ItemNames use pattern name + process label (ItemCode unchanged)."""
    names = dict(payload.get('item_names') or {})
    for pi in payload.get('process_items') or []:
        code = (pi or '').strip()
        if code and code not in names:
            names[code] = unit1_process_item_description(code)
    if names:
        payload['item_names'] = names


class SapPushService:
    """Push generated item codes to SAP B1 Item Master (BOM is created manually in SAP)."""

    @staticmethod
    def preview_item_payloads(generate_payload, config):
        """Build the exact JSON bodies that will be POSTed to SAP Item Master (no API call)."""
        material = generate_payload.get('material_type', '')
        thickness = parse_thickness(generate_payload.get('thickness'))
        coating = generate_payload.get('coating', '')
        fg_code = generate_payload.get('fg_code', '')
        th_label = thickness_display(thickness) if thickness is not None else ''
        fg_name = resolve_fg_display_name(generate_payload) or generate_payload.get('fg_name') or f'{material} {th_label} {coating} FG'.strip()

        fg_group = int(config.get('SAP_FG_ITEMS_GROUP', 100))
        comp_group = int(config.get('SAP_COMPONENT_ITEMS_GROUP', 115))
        chapter_id = resolve_sap_chapter_id(config, None)
        if config.get('SAP_BASE_URL'):
            try:
                preview_client = SapServiceLayerClient(
                    config.get('SAP_BASE_URL'),
                    config.get('SAP_USER'),
                    config.get('SAP_PASSWORD'),
                    company_db=config.get('SAP_COMPANY_DB'),
                    verify_ssl=config.get('SAP_SSL_VERIFY', True),
                )
                chapter_id = resolve_sap_chapter_id(config, preview_client)
            except Exception:
                pass

        def build(item_code, item_name, group, sales, warehouse):
            return build_sap_item_create_payload(
                config,
                item_code=item_code,
                item_name=item_name,
                items_group_code=group,
                is_fg=bool(sales),
                chapter_id=chapter_id,
                warehouse=warehouse,
            )

        items = []
        fg_mt = sap_material_type_for_group(config, fg_group)
        items.append({
            'role': 'Finished Good',
            'item_code': fg_code,
            'items_group_code': fg_group,
            'material_type': fg_mt,
            'material_type_label': sap_material_type_label(fg_mt),
            'endpoint': 'POST /b1s/v1/Items',
            'payload': build(
                fg_code,
                fg_name,
                fg_group,
                True,
                WarehouseMappingService.for_process('FG'),
            ),
        })
        for pi in generate_payload.get('process_items', []):
            proc = pi.split('-')[-1] if '-' in pi else ''
            proc_group = sap_process_items_group(config)
            comp_mt = sap_material_type_for_group(config, proc_group)
            items.append({
                'role': f'Process ({proc})',
                'item_code': pi,
                'items_group_code': proc_group,
                'material_type': comp_mt,
                'material_type_label': sap_material_type_label(comp_mt),
                'endpoint': 'POST /b1s/v1/Items',
                'payload': build_sap_process_component_payload(
                    config,
                    item_code=pi,
                    item_name=unit1_process_item_description(pi),
                    chapter_id=chapter_id,
                    warehouse=WarehouseMappingService.for_process(proc),
                ),
            })
        uom_meta = sap_uom_preview_meta(config, chapter_id=chapter_id)
        return {
            'api': 'SAP Business One Service Layer — Item Master only (BOM not sent)',
            'unit_of_measure': uom_meta['code'],
            'uom_note': uom_meta['note'],
            'uom_config': {
                'from_env': {
                    'SAP_UOM_CODE': config.get('SAP_UOM_CODE', 'KGS'),
                    'SAP_UOM_GROUP_ENTRY': config.get('SAP_UOM_GROUP_ENTRY'),
                    'SAP_UOM_KGS_ENTRY': config.get('SAP_UOM_KGS_ENTRY'),
                    'SAP_PACK_UOM_CODE': config.get('SAP_PACK_UOM_CODE'),
                    'SAP_MATERIAL_TYPE_FG': config.get('SAP_MATERIAL_TYPE_FG'),
                    'SAP_MATERIAL_TYPE_COMPONENT': config.get('SAP_MATERIAL_TYPE_COMPONENT'),
                },
                'payload_fields': uom_meta['fields'],
            },
            'items': items,
        }

    def __init__(self, config):
        self.config = config
        self.client = SapServiceLayerClient(
            config.get('SAP_BASE_URL'),
            config.get('SAP_USER'),
            config.get('SAP_PASSWORD'),
            company_db=config.get('SAP_COMPANY_DB'),
            verify_ssl=config.get('SAP_SSL_VERIFY', True),
            retries=int(config.get('SAP_RETRY', 3)),
        )
        self.fg_group = int(config.get('SAP_FG_ITEMS_GROUP', 100))
        self.component_group = int(config.get('SAP_COMPONENT_ITEMS_GROUP', 115))
        self.chapter_id = resolve_sap_chapter_id(config, self.client)

    def _item_exists(self, item_code):
        try:
            data = self.client.get(self.client.item_path(item_code))
            return data is not None
        except Exception:
            return False

    def _build_item_payload(
        self,
        item_code,
        item_name,
        items_group_code,
        sales_item,
        warehouse,
    ):
        return build_sap_item_create_payload(
            self.config,
            item_code=item_code,
            item_name=item_name,
            items_group_code=items_group_code,
            is_fg=bool(sales_item),
            chapter_id=self.chapter_id,
            warehouse=warehouse,
        )

    def _sync_fields(self, items_group_code: int, *, is_fg: bool = False):
        """Item group + matching material type + UoM/tax/planning/valuation."""
        return sap_item_sync_patch_fields(
            self.config,
            items_group_code=items_group_code,
            is_fg=is_fg,
            chapter_id=self.chapter_id,
        )

    def _items_group_for_role(self, is_fg: bool) -> int:
        return self.fg_group if is_fg else self.component_group

    def _fetch_fg_row(self, base_fg_code: str | None) -> dict | None:
        code = (base_fg_code or '').strip()
        if not code:
            return None
        try:
            return self.client.get(self.client.item_path(code))
        except Exception:
            return None

    def push_item(self, item_code, item_name, *, is_fg=False, warehouse=None, base_fg_code=None):
        is_process = (
            not is_fg
            and is_process_routing_item_code(item_code, base_fg_code)
        )
        items_group_code = (
            self.fg_group
            if is_fg
            else (sap_process_items_group(self.config) if is_process else self.component_group)
        )
        sync = (
            sap_process_component_sync_patch_fields(
                self.config,
                chapter_id=self.chapter_id,
                fg_item_row=self._fetch_fg_row(base_fg_code),
            )
            if is_process
            else self._sync_fields(items_group_code, is_fg=is_fg)
        )
        display_name = (item_name or '').strip()[:100]
        if self._item_exists(item_code):
            patch_body = dict(sync)
            if display_name and display_name.casefold() != (item_code or '').strip().casefold():
                patch_body['ItemName'] = display_name
            self.client.patch(self.client.item_path(item_code), patch_body)
            label = sap_material_type_label(sync.get('MaterialType', ''))
            hsn = self.config.get('SAP_HSN_CODE', '3921.90.94')
            name_note = ' + ItemName synced' if 'ItemName' in patch_body else ''
            return {
                'status': 'updated',
                'reason': (
                    f'group {items_group_code} + Material Type ({label}) + '
                    f'HSN {hsn} + Tax {sync.get("GSTTaxCategory")} synced{name_note}'
                ),
                'ItemCode': item_code,
                'ItemsGroupCode': items_group_code,
                'MaterialType': sync.get('MaterialType'),
            }

        if is_fg:
            wh = warehouse or WarehouseMappingService.for_process('FG')
            payload = self._build_item_payload(
                item_code,
                item_name,
                self.fg_group,
                sales_item=True,
                warehouse=wh,
            )
        elif is_process:
            proc = item_code.split('-')[-1] if '-' in item_code else ''
            wh = warehouse or WarehouseMappingService.for_process(proc)
            payload = build_sap_process_component_payload(
                self.config,
                item_code=item_code,
                item_name=item_name,
                chapter_id=self.chapter_id,
                fg_item_row=self._fetch_fg_row(base_fg_code),
                warehouse=wh,
            )
        else:
            proc = item_code.split('-')[-1] if '-' in item_code else ''
            wh = warehouse or WarehouseMappingService.for_process(proc)
            payload = self._build_item_payload(
                item_code,
                item_name,
                self.component_group,
                sales_item=False,
                warehouse=wh,
            )

        result = self.client.post('/b1s/v1/Items', payload)
        return {
            'status': 'created',
            'ItemCode': item_code,
            'ItemsGroupCode': payload.get('ItemsGroupCode'),
            'MaterialType': payload.get('MaterialType'),
            'response': result,
        }

    def push_item_master(self, payload):
        """
        Push FG + all process items to SAP Item Master only.
        BOM is not pushed — user builds BOM manually in SAP.
        """
        if not self.config.get('SAP_BASE_URL'):
            raise ValueError('SAP_BASE_URL is not configured. Add it to .env (you can set it tomorrow).')

        fg_code = payload.get('fg_code')
        if not fg_code:
            raise ValueError('fg_code is required')

        process_items = list(payload.get('process_items') or [])
        _enrich_process_item_names(payload)
        material = payload.get('material_type', '')
        thickness = parse_thickness(payload.get('thickness'))
        coating = payload.get('coating', '')
        th_label = thickness_display(thickness) if thickness is not None else ''
        fg_name = resolve_fg_display_name(payload) or payload.get('fg_name') or f'{material} {th_label} {coating} FG'.strip()

        results = []

        fg_result = self.push_item(
            fg_code, fg_name, is_fg=resolve_is_fg(fg_code, fg_code, process_items),
        )
        results.append({'type': 'fg', 'item': fg_code, **fg_result})

        for pi in process_items:
            proc = pi.split('-')[-1] if '-' in pi else ''
            comp_name = payload.get('item_names', {}).get(pi) or unit1_process_item_description(pi)
            comp_result = self.push_item(
                pi,
                comp_name,
                is_fg=resolve_is_fg(pi, fg_code, process_items),
                base_fg_code=fg_code,
            )
            results.append({'type': 'component', 'item': pi, **comp_result})

        created = sum(1 for r in results if r.get('status') == 'created')
        updated = sum(1 for r in results if r.get('status') == 'updated')
        skipped = sum(1 for r in results if r.get('status') == 'skipped')

        return {
            'status': 'completed',
            'summary': {
                'created': created,
                'updated': updated,
                'skipped': skipped,
                'total': len(results),
            },
            'responses': results,
        }

    def push_item_if_missing(self, item_code, item_name, *, is_fg=False, warehouse=None):
        """Create when missing; when present, sync group/UoM and refresh ItemName."""
        if self._item_exists(item_code):
            result = self.push_item(item_code, item_name, is_fg=is_fg, warehouse=warehouse)
            result['item'] = item_code
            if result.get('status') == 'updated':
                result['status'] = 'skipped'
                result['reason'] = 'already exists in SAP (ItemName refreshed if changed)'
            return result
        result = self.push_item(item_code, item_name, is_fg=is_fg, warehouse=warehouse)
        result['item'] = item_code
        return result

    def _product_tree_exists(self, tree_code: str) -> bool:
        try:
            return self.client.get(self.client.product_tree_path(tree_code)) is not None
        except Exception:
            return False

    def upsert_product_tree(
        self,
        parent_code: str,
        child_code: str,
        quantity: float,
        *,
        parent_warehouse: str,
        child_warehouse: str,
    ):
        line = {
            'ItemCode': child_code,
            'Quantity': float(quantity),
            'Warehouse': child_warehouse,
            'IssueMethod': 'im_Manual',
        }
        payload = {
            'TreeCode': parent_code,
            'TreeType': 'iProductionTree',
            'Quantity': 1,
            'Warehouse': parent_warehouse,
            'ProductTreeLines': [line],
        }
        # SAP Service Layer PATCH on ProductTrees can append to ProductTreeLines,
        # leading to duplicate lines on repeated pushes. For idempotency, delete
        # existing tree and recreate it.
        if self._product_tree_exists(parent_code):
            self.client.delete(self.client.product_tree_path(parent_code))
            result = self.client.post('/b1s/v1/ProductTrees', payload)
            return {'status': 'recreated', 'tree_code': parent_code, 'child': child_code, 'response': result}
        result = self.client.post('/b1s/v1/ProductTrees', payload)
        return {'status': 'created', 'tree_code': parent_code, 'child': child_code, 'response': result}

    def push_bom_lines(self, lines: list):
        if not lines:
            raise ValueError('No BOM lines — select raw material and save first.')
        results = []
        for row in sorted(lines, key=lambda x: x.get('sort_order', 0), reverse=True):
            res = self.upsert_product_tree(
                row['parent'],
                row['child'],
                row['quantity'],
                parent_warehouse=row.get('parent_warehouse') or WarehouseMappingService.for_process('FG'),
                child_warehouse=row.get('child_warehouse') or WarehouseMappingService.for_process('RM'),
            )
            results.append({'parent': row['parent'], 'child': row['child'], **res})
        return {
            'status': 'completed',
            'summary': {
                'created': sum(1 for r in results if r.get('status') == 'created'),
                'recreated': sum(1 for r in results if r.get('status') == 'recreated'),
                'updated': sum(1 for r in results if r.get('status') == 'updated'),
                'total': len(results),
            },
            'trees': results,
        }

    def ensure_rm_in_sap(self, item_code: str):
        if not self._item_exists(item_code):
            raise ValueError(
                f'Raw material "{item_code}" not in SAP. Sync Item Master from SAP first.',
            )

    def push_items_and_bom(self, payload: dict, bom_lines: list):
        """
        Missing FG/process items → create in SAP.
        Existing items → skip item push.
        Always push / update multi-level production BOM.
        """
        fg_code = payload.get('fg_code')
        if not fg_code:
            raise ValueError('fg_code is required')

        process_items = list(payload.get('process_items') or [])
        _enrich_process_item_names(payload)
        material = payload.get('material_type', '')
        thickness = parse_thickness(payload.get('thickness'))
        coating = payload.get('coating', '')
        th_label = thickness_display(thickness) if thickness is not None else ''
        fg_name = resolve_fg_display_name(payload) or payload.get('fg_name') or f'{material} {th_label} {coating} FG'.strip()

        item_results = []
        item_results.append({
            'type': 'fg',
            **self.push_item_if_missing(
                fg_code, fg_name, is_fg=True,
            ),
        })
        for pi in process_items:
            proc = pi.split('-')[-1] if '-' in pi else ''
            comp_name = payload.get('item_names', {}).get(pi) or unit1_process_item_description(pi)
            item_results.append({
                'type': 'component',
                **self.push_item_if_missing(pi, comp_name, is_fg=False),
            })

        rm = (payload.get('raw_material_item_code') or '').strip()
        if rm:
            self.ensure_rm_in_sap(rm)

        bom_log = self.push_bom_lines(bom_lines)
        return {
            'status': 'completed',
            'items': {
                'responses': item_results,
                'summary': {
                    'created': sum(1 for r in item_results if r.get('status') == 'created'),
                    'skipped': sum(1 for r in item_results if r.get('status') == 'skipped'),
                    'total': len(item_results),
                },
            },
            'bom': bom_log,
        }

    def delete_bom_trees(self, tree_codes: list):
        """
        Delete ProductTrees (BOM) in SAP for given parent item codes.
        Does NOT delete items from SAP.
        """
        results = []
        deleted = 0
        missing = 0
        for code in tree_codes or []:
            c = (code or '').strip()
            if not c:
                continue
            ok = self.client.delete(self.client.product_tree_path(c))
            if ok:
                deleted += 1
                results.append({'tree_code': c, 'status': 'deleted'})
            else:
                missing += 1
                results.append({'tree_code': c, 'status': 'not_found'})
        return {
            'status': 'completed',
            'summary': {'deleted': deleted, 'not_found': missing, 'total': len(results)},
            'trees': results,
        }
