export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone?: string | null;
  is_active: boolean;
  is_verified: boolean;
  customer_id?: string | null;
  roles: string[];
  permissions: string[];
  last_login_at?: string | null;
  created_at: string;
}

export interface CompanySettings {
  id: string;
  legal_name?: string | null;
  trade_name?: string | null;
  registered_address?: string | null;
  city?: string | null;
  state?: string | null;
  country_code?: string | null;
  gstin?: string | null;
  iec_code?: string | null;
  pan?: string | null;
  logo_object_key?: string | null;
  bank_name?: string | null;
  bank_account_name?: string | null;
  bank_account_number?: string | null;
  bank_ifsc?: string | null;
  bank_swift?: string | null;
  default_currency_code: string;
  supported_currencies: string[];
  quotation_prefix: string;
  invoice_prefix: string;
  shipment_prefix: string;
  booking_prefix: string;
  enquiry_prefix: string;
  default_rounding_mode: string;
  default_payment_terms?: string | null;
  min_margin_percent: string;
  approval_amount_threshold: string;
  is_configured: boolean;
  updated_at: string;
}

export interface Port {
  id: string;
  unlocode: string;
  name: string;
  city: string;
  state?: string | null;
  country_code: string;
  port_type: string;
}

export interface Carrier {
  id: string;
  scac_code?: string | null;
  name: string;
  carrier_type: string;
  api_integration_status: string;
}

export interface Vendor {
  id: string;
  vendor_code: string;
  legal_name: string;
  vendor_type: string;
  gstin?: string | null;
  email?: string | null;
  phone?: string | null;
  payment_terms_days: number;
  currency_code: string;
  is_test_data: boolean;
}

export interface Customer {
  id: string;
  customer_code: string;
  legal_name: string;
  trade_name?: string | null;
  gstin?: string | null;
  iec_code?: string | null;
  city?: string | null;
  state?: string | null;
  country_code: string;
  default_currency_code: string;
  credit_limit: string;
  payment_terms_days: number;
  kyc_status: string;
  is_test_data: boolean;
  kyc_documents: Array<{
    id: string;
    doc_type: string;
    file_name: string;
    verification_status: string;
    created_at: string;
  }>;
}

export interface Enquiry {
  id: string;
  enquiry_number: string;
  customer_id: string;
  shipper_name: string;
  consignee_name: string;
  origin_city: string;
  origin_port_id?: string | null;
  destination_city: string;
  destination_port_id?: string | null;
  transport_mode: string;
  shipment_type: string;
  cargo_description: string;
  hs_code?: string | null;
  package_count: number;
  gross_weight_kg: string;
  net_weight_kg: string;
  volume_cbm?: string | null;
  container_type?: string | null;
  container_count: number;
  cargo_value?: string | null;
  cargo_value_currency?: string | null;
  incoterm: string;
  is_dangerous_goods: boolean;
  preferred_shipment_date?: string | null;
  status: string;
  is_test_data: boolean;
  created_at: string;
  attachments: Array<{ id: string; attachment_type: string; file_name: string; sha256_hash: string }>;
}

export interface RateCard {
  id: string;
  rate_code: string;
  source_type: string;
  source_name: string;
  origin_port_id?: string | null;
  destination_port_id?: string | null;
  transport_mode: string;
  shipment_type: string;
  container_type?: string | null;
  currency_code: string;
  valid_from: string;
  valid_to: string;
  is_test_data: boolean;
  components: Array<{
    id: string;
    charge_code: string;
    charge_name: string;
    category: string;
    calc_basis: string;
    unit_rate: string;
    min_amount: string;
    currency_code: string;
    tax_rate_percent: string;
    is_estimated: boolean;
  }>;
}

export interface Quotation {
  id: string;
  quotation_number: string;
  enquiry_id: string;
  customer_id: string;
  origin_port_id: string;
  destination_port_id: string;
  transport_mode: string;
  shipment_type: string;
  incoterm: string;
  currency_code: string;
  freight_subtotal: string;
  origin_subtotal: string;
  destination_subtotal: string;
  other_subtotal: string;
  markup_amount: string;
  tax_total: string;
  grand_total: string;
  completeness_status: string;
  offer_status: string;
  is_confirmed_offer: boolean;
  valid_until: string;
  current_version: number;
  is_test_data: boolean;
  included_services: string[];
  excluded_services: string[];
  items: Array<{
    id: string;
    version_no: number;
    charge_code: string;
    description: string;
    category: string;
    inclusion_status: string;
    source_reference: string;
    source_currency: string;
    quantity: string;
    unit_rate: string;
    fx_rate: string;
    cost_amount: string;
    markup_amount: string;
    sell_amount: string;
    tax_amount: string;
    total_amount: string;
  }>;
}

export interface Shipment {
  id: string;
  shipment_reference: string;
  booking_id: string;
  customer_id: string;
  shipper_name: string;
  consignee_name: string;
  origin_city: string;
  destination_city: string;
  pol_id: string;
  pod_id: string;
  transport_mode: string;
  shipment_type: string;
  incoterm: string;
  vessel_name?: string | null;
  voyage_number?: string | null;
  carrier_booking_ref?: string | null;
  etd?: string | null;
  eta?: string | null;
  status: string;
  cargo_description: string;
  total_packages: number;
  total_gross_weight_kg: string;
  is_test_data: boolean;
  containers: Array<{
    id: string;
    container_number: string;
    container_type: string;
    seal_number?: string | null;
    vgm_weight_kg?: string | null;
    packages_count: number;
    gross_weight_kg: string;
  }>;
  milestones: Array<{
    id: string;
    milestone_code: string;
    title: string;
    location: string;
    event_time: string;
    is_actual: boolean;
    source: string;
  }>;
}
