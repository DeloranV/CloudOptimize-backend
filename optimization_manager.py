import project_enums, aws_mappings, azure_mappings
from filter import filter_stage, find_load_balancer, convert_filtered_to_output
from optimizer_model import OptimizationInput, OptimizationOutput, SolutionProposition
from combinatorial import CombinatorialOptimizer, CandidateSet

async def run_combinatorial_optimization(input_data: OptimizationInput) -> OptimizationOutput:
	selected_providers = input_data.providers or list(project_enums.ProviderEnum)
	selected_continents = input_data.continents or list(project_enums.ContinentEnum)
	best_solutions_per_provider: dict[project_enums.ProviderEnum, SolutionProposition] = dict()
	for provider in selected_providers:
		for continent in selected_continents:
			if continent == project_enums.ContinentEnum.GLOBAL: continue
			if provider == project_enums.ProviderEnum.AWS:
				provider_region_search_space = aws_mappings.continent_to_provider_region[continent]
			else:
				provider_region_search_space = azure_mappings.continent_to_azure_region[continent]
			for provider_region in provider_region_search_space:
				input_data.providers = [provider]
				filtered = await filter_stage(input_data, provider_region)
				load_balancer = await find_load_balancer(provider_region, provider)
				if not filtered or not load_balancer: continue
				current_candidate_set = CandidateSet(
					provider=provider,
					provider_region=provider_region,
					continent=continent,
					virtual_machine_offers=filtered,
					load_balancer_offer=load_balancer[0] if len(load_balancer) > 0 else None
				)
				current_combinatorial_optimizer = CombinatorialOptimizer(current_candidate_set)
				current_solution_proposition = current_combinatorial_optimizer.find_optimal_solution(input_data)
				if not current_solution_proposition: continue
				current_best_solution = best_solutions_per_provider.get(provider)
				if not current_best_solution or current_solution_proposition.total_hourly_rate < current_best_solution.total_hourly_rate:
					best_solutions_per_provider[provider] = current_solution_proposition
	result = OptimizationOutput(
		solution_propositions=[solution for solution in best_solutions_per_provider.values()])
	return result

async def find_optimal_solutions(input_data: OptimizationInput) -> OptimizationOutput:
	if input_data.cluster_search:
		result = await run_combinatorial_optimization(input_data)
	else:
		filtered = await filter_stage(input_data)
		result = convert_filtered_to_output(filtered)
	return result