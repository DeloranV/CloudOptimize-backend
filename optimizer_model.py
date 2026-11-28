import project_enums
import cloud_service_model
from typing import Optional, List
from pydantic import Field, BaseModel

class OptimizationInput(BaseModel):
	cluster_search: bool = False
	num_of_results: int = 1
	providers: Optional[list[project_enums.ProviderEnum]] = None
	continents: Optional[list[project_enums.ContinentEnum]] = None
	instance_families: Optional[list[project_enums.InstanceFamilyEnum]] = None
	tenancies: Optional[list[project_enums.TenancyEnum]] = None
	min_vcpu: int
	min_memory_gb: float
	min_storage_gb: float = 0.0
	min_gpu_count: float = 0.0
	min_gpu_memory_gb: Optional[float] = None
	operating_systems: Optional[list[project_enums.OperatingSystemEnum]] = None
	purchase_options: Optional[list[project_enums.PurchaseOptionEnum]] = None
	reserved_upfront_variants: Optional[list[project_enums.ReservedUpfrontVariantEnum]] = None
	reserved_term_periods: Optional[list[project_enums.ReservedTermPeriodEnum]] = None
	max_hourly_budget: Optional[float] = None

class VirtualMachineProposition(BaseModel):
	provider_sku: str
	num_of_instances: int
	subtotal_hourly_rate: float
	virtual_machine_specs: cloud_service_model.VirtualMachineSpecs
	offer_term: cloud_service_model.OfferTerm

class LoadBalancerProposition(BaseModel):
	provider_sku: str
	subtotal_hourly_rate: float
	load_balancer_name: str
	offer_term: cloud_service_model.OfferTerm

class SolutionProposition(BaseModel):
	provider: project_enums.ProviderEnum
	provider_region: str
	continent: project_enums.ContinentEnum
	total_hourly_rate: float
	load_balancer_proposition: Optional[LoadBalancerProposition] = None
	virtual_machine_propositions: list[VirtualMachineProposition]

class OptimizationOutput(BaseModel):
	solution_propositions: list[SolutionProposition]