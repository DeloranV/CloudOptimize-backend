from beanie import Document, Indexed, init_beanie
from typing import Optional, List

from pydantic import Field, BaseModel
from pymongo import ASCENDING, IndexModel
import project_enums

class OfferTerm(BaseModel):
	provider_offer_code: str
	purchase_option: project_enums.PurchaseOptionEnum
	reserved_upfront_variant: Optional[project_enums.ReservedUpfrontVariantEnum] = None
	reserved_term_period: Optional[project_enums.ReservedTermPeriodEnum] = None
	hourly_rate: float

class VirtualMachineSpecs(BaseModel):
	instance_family: project_enums.InstanceFamilyEnum
	instance_name: str
	tenancy: project_enums.TenancyEnum
	vcpu: int
	memory_gb: float
	storage_gb: float
	gpu_count: float = 0.0
	gpu_memory_gb: Optional[float] = None
	cpu_model: Optional[str] = None
	cpu_arch: Optional[str] = None
	cpu_clock_spd: Optional[str] = None
	operating_system: project_enums.OperatingSystemEnum

class CloudService(BaseModel):
	provider: project_enums.ProviderEnum
	provider_sku: str
	provider_region: str
	continent: project_enums.ContinentEnum
	service_type: project_enums.ServiceTypeEnum

class VirtualMachineOffer(Document, CloudService):
	virtual_machine_specs: VirtualMachineSpecs
	offer_terms: list[OfferTerm]

	class Settings:
		indexes = [
			IndexModel(
				[
					("provider", ASCENDING),
					("continent", ASCENDING),
					("virtual_machine_specs.operating_system", ASCENDING),
					("virtual_machine_specs.instance_family", ASCENDING),
					("virtual_machine_specs.tenancy", ASCENDING),
					("virtual_machine_specs.vcpu", ASCENDING),
					("virtual_machine_specs.memory_gb", ASCENDING),
				],
				name="ix_vm_offer_filter",
			),
			IndexModel(
				[
					("provider", ASCENDING),
					("provider_region", ASCENDING),
				],
				name="ix_vm_offer_region",
			),
		]

class LoadBalancerOffer(Document, CloudService):
	load_balancer_name: str
	offer_term: OfferTerm