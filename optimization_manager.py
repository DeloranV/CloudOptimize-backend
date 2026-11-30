import project_enums, aws_mappings, azure_mappings
from filter import filter_stage, find_load_balancer, convert_filtered_to_output
from optimizer_model import OptimizationInput, OptimizationOutput, SolutionProposition
from combinatorial import CombinatorialOptimizer, CandidateSet

all_providers = [p for p in project_enums.ProviderEnum]
all_continents = [c for c in project_enums.ContinentEnum]

async def find_optimal_solutions(input_data: OptimizationInput) -> OptimizationOutput:
	if input_data.cluster_search:
		selected_providers: list[project_enums.ProviderEnum] = input_data.providers if input_data.providers else all_providers
		selected_continents: list[
			project_enums.ContinentEnum] = input_data.continents if input_data.continents else all_continents
		all_solution_propositions: list[SolutionProposition] = list()
		for provider in selected_providers:
			for continent in selected_continents:
				provider_region_search_space = str()
				if provider == project_enums.ProviderEnum.AWS:
					provider_region_search_space = aws_mappings.continent_to_provider_region[continent]
				else: provider_region_search_space = azure_mappings.continent_to_azure_region[continent]
				for provider_region in provider_region_search_space:
					input_data.providers = [provider]
					filtered = await filter_stage(input_data, provider_region)
					load_balancer = await find_load_balancer(provider_region, provider)
					current_candidate_set = CandidateSet(
						provider=provider,
						provider_region=provider_region,
						continent=continent,
						virtual_machine_offers=filtered,
						load_balancer_offer=load_balancer[0] if len(load_balancer) > 0 else None
					)
					current_combinatorial_optimizer = CombinatorialOptimizer(current_candidate_set)
					current_solution_proposition = current_combinatorial_optimizer.findOptimalSolution(input_data)
					all_solution_propositions.append(current_solution_proposition)
		best_solutions_per_provider: dict[project_enums.ProviderEnum, SolutionProposition] = dict()
		for solution in all_solution_propositions:
			if solution.provider == project_enums.ProviderEnum.AWS:
				if not solution.virtual_machine_propositions: continue
				if not best_solutions_per_provider.get(project_enums.ProviderEnum.AWS) or solution.total_hourly_rate < \
						best_solutions_per_provider[project_enums.ProviderEnum.AWS].total_hourly_rate:
					best_solutions_per_provider[project_enums.ProviderEnum.AWS] = solution
			else:
				if not solution.virtual_machine_propositions: continue
				if not best_solutions_per_provider.get(project_enums.ProviderEnum.Azure) or solution.total_hourly_rate < \
						best_solutions_per_provider[project_enums.ProviderEnum.Azure].total_hourly_rate:
					best_solutions_per_provider[project_enums.ProviderEnum.Azure] = solution
		result = OptimizationOutput(
			solution_propositions=[solution for solution in best_solutions_per_provider.values()])
	else:
		filtered = await filter_stage(
			input_data)  # should i not create a task here ? filter_stage is a regular coroutine, not a task, awaiting it will be sync
		result = convert_filtered_to_output(filtered)
	return result