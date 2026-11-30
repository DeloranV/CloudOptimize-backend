import project_enums
import cloud_service_model
from typing import Optional, List, Annotated
from typing_extensions import Self
from pydantic import Field, BaseModel, model_validator

class OptimizationInput(BaseModel):
	cluster_search: bool = True
	num_of_results: Annotated[int | None, Field(gt=0)] = None
	providers: Optional[list[project_enums.ProviderEnum]] = None
	continents: Optional[list[project_enums.ContinentEnum]] = None
	instance_families: Optional[list[project_enums.InstanceFamilyEnum]] = None
	tenancies: Optional[list[project_enums.TenancyEnum]] = None
	min_vcpu: int
	min_memory_gb: float
	min_storage_gb: float = 0.0
	min_gpu_count: float = 0.0
	min_gpu_memory_gb: Annotated[Optional[float], Field(gt=0)] = None
	operating_systems: Optional[list[project_enums.OperatingSystemEnum]] = None
	purchase_options: Optional[list[project_enums.PurchaseOptionEnum]] = None
	reserved_upfront_variants: Optional[list[project_enums.ReservedUpfrontVariantEnum]] = None
	reserved_term_periods: Optional[list[project_enums.ReservedTermPeriodEnum]] = None
	max_hourly_budget: Annotated[Optional[float], Field(gt=0)] = None

	# TODO are these "else" brnaches needed when raising ?
	@model_validator(mode='after')
	def check_cluster_search_num_of_instances(self) -> Self:
		if self.cluster_search and self.num_of_results: raise ValueError(
			"When cluster_search=true, num_of_results shall be null")
		else: return self

	@model_validator(mode='after')
	def check_azure_min_gpu_memory_gb(self) -> Self:
		if self.providers and project_enums.ProviderEnum.Azure in self.providers and self.min_gpu_memory_gb: raise ValueError(
			"When 'Azure' is selected, min_gpu_memory_gb shall be null"
		)
		else: return self

	@model_validator(mode='after')
	def check_on_demand_no_reserved_options(self) -> Self:
		if self.purchase_options and project_enums.PurchaseOptionEnum.ON_DEMAND in self.purchase_options and (
				self.reserved_term_periods or self.reserved_upfront_variants): raise ValueError(
			"When 'OnDemand' purchase option is selected, reserved_term_periods or reserved_upfront_variants shall be null"
		)
		else: return self

	@model_validator(mode='after')
	def check_gpu_specs_instance_family(self) -> Self:
		if self.instance_families and project_enums.InstanceFamilyEnum.GPU_OPTIMIZED not in self.instance_families and self.min_gpu_count > 0.0 or self.min_gpu_memory_gb:
			raise ValueError("If min_gpu_count or min_gpu_memory_gb are greater than 0.0, GpuOptimized instance family shall be included")
		else: return self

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