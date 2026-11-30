import project_enums
from cloud_service_model import VirtualMachineOffer, VirtualMachineSpecs, LoadBalancerOffer
from optimizer_model import OptimizationInput, OptimizationOutput, VirtualMachineProposition, SolutionProposition

def convert_filtered_to_output(output_data: list[VirtualMachineOffer]) -> OptimizationOutput:
    solution_propositions = list()
    for virtual_machine_offer in output_data:
        virtual_machine_proposition = VirtualMachineProposition(
            provider_sku=virtual_machine_offer.provider_sku,
            num_of_instances=1,
            subtotal_hourly_rate=virtual_machine_offer.offer_terms[0].hourly_rate,	# TODO should be sorted with cheapest first or something ?
            virtual_machine_specs=virtual_machine_offer.virtual_machine_specs,
            offer_term=virtual_machine_offer.offer_terms[0]	# TODO same as above ?
        )
        solution_proposition = SolutionProposition(
            provider=virtual_machine_offer.provider,
            provider_region=virtual_machine_offer.provider_region,
            continent=virtual_machine_offer.continent,
            total_hourly_rate=virtual_machine_proposition.subtotal_hourly_rate,
            virtual_machine_propositions=[virtual_machine_proposition]
        )
        solution_propositions.append(solution_proposition)
    optimization_output = OptimizationOutput(solution_propositions=solution_propositions)
    return optimization_output

async def filter_stage(input_data: OptimizationInput,
                       provider_region: str = None) -> list[VirtualMachineOffer]:
    search_filter = dict()
    limit = 100 # TODO ADJUST ACCORDING TO BENCHMARKS
    if not input_data.cluster_search:
        if input_data.num_of_results: limit = input_data.num_of_results
        else: limit = 25
    if provider_region:
        search_filter["provider_region"] = provider_region
    if not input_data.cluster_search:
        search_filter["virtual_machine_specs.vcpu"] = {"$gte": input_data.min_vcpu}
        search_filter["virtual_machine_specs.memory_gb"] = {"$gte": input_data.min_memory_gb}
        search_filter["virtual_machine_specs.storage_gb"] = {"$gte": input_data.min_storage_gb}
        search_filter["virtual_machine_specs.gpu_count"] = {"$gte": input_data.min_gpu_count}

    if input_data.providers: search_filter["provider"] = { "$in": [provider.value for provider in input_data.providers] }
    if input_data.continents: search_filter["continent"] = { "$in": [continent.value for continent in input_data.continents] }
    if input_data.instance_families:
        search_filter["virtual_machine_specs.instance_family"] = {"$in": [instance_family.value for instance_family in input_data.instance_families]}
    if input_data.tenancies:
        search_filter["virtual_machine_specs.tenancy"] = {"$in": [tenancy.value for tenancy in input_data.tenancies]}
    if input_data.operating_systems:
        search_filter["virtual_machine_specs.operating_system"] = {"$in": [operating_system.value for operating_system in input_data.operating_systems]}

    offer_terms_filters = dict()
    if input_data.purchase_options:
        offer_terms_filters["purchase_option"] = { "$in": [purchase_option.value for purchase_option in input_data.purchase_options] }
    if input_data.reserved_upfront_variants:
        offer_terms_filters["reserved_upfront_variant"] = { "$in": [upfront_variant.value for upfront_variant in input_data.reserved_upfront_variants] }
    if input_data.reserved_term_periods:
        offer_terms_filters["reserved_term_period"] = { "$in": [reserved_term_period.value for reserved_term_period in input_data.reserved_term_periods] }
    if input_data.max_hourly_budget is not None:
        offer_terms_filters["hourly_rate"] = { "$lte": input_data.max_hourly_budget }
    if offer_terms_filters: search_filter["offer_terms"] = { "$elemMatch": offer_terms_filters }

    if input_data.min_gpu_memory_gb is not None:
        search_filter["virtual_machine_specs.gpu_memory_gb"] = {"$gte": input_data.min_gpu_memory_gb}

    aggregate_pipeline = [{"$unwind": "$offer_terms"}]
    if offer_terms_filters: aggregate_pipeline.append({"$match": {f"offer_terms.{k}": v for k, v in offer_terms_filters.items()}})
    aggregate_pipeline.extend([
        {"$sort": {'offer_terms.hourly_rate': 1}},
        {"$limit": limit},
        {"$set": {"offer_terms": ["$offer_terms"]}}])

# TODO if we are interested only in the single cheapest term that satisfies the conditions, maybe dont $set back to list
# and instead keep it as a single field

    filtered_list: list[VirtualMachineOffer] = await VirtualMachineOffer.find(
        search_filter).aggregate(aggregate_pipeline, projection_model=VirtualMachineOffer).to_list()
    return filtered_list

async def find_load_balancer(provider_region: str, provider: project_enums.ProviderEnum) -> list[LoadBalancerOffer]:
    if provider == project_enums.ProviderEnum.Azure:
        result = await LoadBalancerOffer.find(LoadBalancerOffer.provider_region == project_enums.ContinentEnum.GLOBAL).to_list()
    else: result = await LoadBalancerOffer.find(LoadBalancerOffer.provider_region == provider_region).to_list()
    return result
