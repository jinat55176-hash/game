#include "JashoreMissionComponent.h"

#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Engine/World.h"
#include "JashoreMissionMarker.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

UJashoreMissionComponent::UJashoreMissionComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
}

void UJashoreMissionComponent::BeginPlay()
{
	Super::BeginPlay();

	if (!LoadMissionData() && Missions.Num() == 0)
	{
		AddFallbackMissions();
	}

	ActiveMissionIndex = Missions.Num() > 0 ? 0 : INDEX_NONE;
	Score = 0;
	StatusMessage = FText::FromString(TEXT("Travel to the active objective and press E."));
	CreateMissionMarkers();
	UpdateMissionMarkers();
}

bool UJashoreMissionComponent::LoadMissionData()
{
	if (!bLoadMissionDataFromDisk)
	{
		return false;
	}

	const FString FilePath = FPaths::Combine(
		FPaths::ProjectDir(), TEXT("Content/JashoreData/missions.json"));
	FString JsonText;
	if (!FFileHelper::LoadFileToString(JsonText, *FilePath))
	{
		UE_LOG(LogTemp, Warning, TEXT("Jashore mission data not found at %s; using fallback missions."), *FilePath);
		return false;
	}

	TSharedRef<TJsonReader> Reader = TJsonReaderFactory<>::Create(JsonText);
	TSharedPtr<FJsonObject> Root;
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		UE_LOG(LogTemp, Warning, TEXT("Could not parse Jashore mission data at %s."), *FilePath);
		return false;
	}

	const TArray<TSharedPtr<FJsonValue>>& MissionValues = Root->GetArrayField(TEXT("missions"));
	if (MissionValues.Num() == 0)
	{
		return false;
	}

	const double UnitsPerMeter = Root->HasField(TEXT("units_per_meter"))
		? Root->GetNumberField(TEXT("units_per_meter")) : 100.0;
	TArray<FJashoreMission> LoadedMissions;

	for (const TSharedPtr<FJsonValue>& Value : MissionValues)
	{
		const TSharedPtr<FJsonObject> Object = Value->AsObject();
		if (!Object.IsValid())
		{
			continue;
		}

		FJashoreMission Mission;
		Mission.Id = FName(*Object->GetStringField(TEXT("id")));
		Mission.Title = FText::FromString(Object->GetStringField(TEXT("title")));
		Mission.Description = FText::FromString(Object->GetStringField(TEXT("description")));
		Mission.TargetLocation = FVector(
			Object->GetNumberField(TEXT("x")) * UnitsPerMeter,
			Object->GetNumberField(TEXT("y")) * UnitsPerMeter,
			Object->GetNumberField(TEXT("z")) * UnitsPerMeter);
		Mission.CompletionRadius = FMath::Max(
			100.0f, static_cast<float>(Object->GetNumberField(TEXT("radius_m")) * UnitsPerMeter));
		Mission.RewardPoints = static_cast<int32>(Object->GetNumberField(TEXT("reward")));
		Mission.bCompleted = false;
		LoadedMissions.Add(Mission);
	}

	if (LoadedMissions.Num() == 0)
	{
		return false;
	}

	Missions = LoadedMissions;
	return true;
}

void UJashoreMissionComponent::AddFallbackMissions()
{
	Missions.Reset();
	auto AddMission = [this](
		const TCHAR* Id, const TCHAR* Title, const TCHAR* Description,
		float X, float Y, float Z, float RadiusMeters, int32 Reward)
	{
		FJashoreMission Mission;
		Mission.Id = FName(Id);
		Mission.Title = FText::FromString(FString(Title));
		Mission.Description = FText::FromString(FString(Description));
		Mission.TargetLocation = FVector(X * 100.0f, Y * 100.0f, Z * 100.0f);
		Mission.CompletionRadius = RadiusMeters * 100.0f;
		Mission.RewardPoints = Reward;
		Missions.Add(Mission);
	};

	// Coordinates come from jashore_city/data/landmarks.json.
	AddMission(TEXT("town_hall"), TEXT("Town Hall Orientation"),
		TEXT("Visit Jashore Town Hall Maydan and press E at the objective."), -107.5f, -40.9f, 0.2f, 10.0f, 100);
	AddMission(TEXT("sadar_hospital"), TEXT("Sadar Hospital Visit"),
		TEXT("Travel to Jessore 250 bed General Hospital and press E."), -99.7f, 432.6f, 0.2f, 10.0f, 150);
	AddMission(TEXT("mm_college"), TEXT("College Visit"),
		TEXT("Visit Govt. Michael Madhusudan College and press E."), -773.3f, -390.2f, 0.2f, 12.0f, 200);
	AddMission(TEXT("municipal_park"), TEXT("Park Visit"),
		TEXT("Explore Jashore Municipal Park and press E at the objective."), -83.6f, 2197.4f, 0.2f, 12.0f, 250);
}

bool UJashoreMissionComponent::TryInteract()
{
	FJashoreMission* ActiveMission = GetActiveMission();
	if (!ActiveMission)
	{
		StatusMessage = FText::FromString(TEXT("All Jashore missions are complete."));
		return false;
	}

	const float Distance = GetDistanceToActiveMission();
	if (Distance < 0.0f || Distance > ActiveMission->CompletionRadius)
	{
		StatusMessage = FText::FromString(FString::Printf(
			TEXT("Objective is %.1f m away. Travel closer and press E."), FMath::Max(0.0f, Distance) / 100.0f));
		return false;
	}

	ActiveMission->bCompleted = true;
	Score += ActiveMission->RewardPoints;
	StatusMessage = FText::FromString(FString::Printf(
		TEXT("Completed: %s (+%d points)"), *ActiveMission->Title.ToString(), ActiveMission->RewardPoints));
	AdvanceToNextMission();
	UpdateMissionMarkers();
	return true;
}

void UJashoreMissionComponent::CreateMissionMarkers()
{
	MissionMarkers.Reset();
	if (!GetWorld())
	{
		return;
	}

	for (const FJashoreMission& Mission : Missions)
	{
		AJashoreMissionMarker* Marker = GetWorld()->SpawnActor<AJashoreMissionMarker>(
			AJashoreMissionMarker::StaticClass(), Mission.TargetLocation, FRotator::ZeroRotator);
		MissionMarkers.Add(TWeakObjectPtr<AJashoreMissionMarker>(Marker));
	}
}

void UJashoreMissionComponent::UpdateMissionMarkers()
{
	for (int32 Index = 0; Index < MissionMarkers.Num(); ++Index)
	{
		AJashoreMissionMarker* Marker = MissionMarkers[Index].Get();
		if (!Marker)
		{
			continue;
		}
		const bool bCompleted = Missions.IsValidIndex(Index) && Missions[Index].bCompleted;
		Marker->SetMarkerState(Index == ActiveMissionIndex, bCompleted);
	}
}

void UJashoreMissionComponent::AdvanceToNextMission()
{
	ActiveMissionIndex = INDEX_NONE;
	for (int32 Index = 0; Index < Missions.Num(); ++Index)
	{
		if (!Missions[Index].bCompleted)
		{
			ActiveMissionIndex = Index;
			break;
		}
	}
}

const FJashoreMission* UJashoreMissionComponent::GetActiveMission() const
{
	return Missions.IsValidIndex(ActiveMissionIndex) ? &Missions[ActiveMissionIndex] : nullptr;
}

FJashoreMission* UJashoreMissionComponent::GetActiveMission()
{
	return Missions.IsValidIndex(ActiveMissionIndex) ? &Missions[ActiveMissionIndex] : nullptr;
}

FText UJashoreMissionComponent::GetActiveMissionTitle() const
{
	const FJashoreMission* ActiveMission = GetActiveMission();
	return ActiveMission ? ActiveMission->Title : FText::FromString(TEXT("All missions complete"));
}

FText UJashoreMissionComponent::GetActiveMissionDescription() const
{
	const FJashoreMission* ActiveMission = GetActiveMission();
	return ActiveMission ? ActiveMission->Description : FText::FromString(TEXT("You explored the Jashore prototype."));
}

FVector UJashoreMissionComponent::GetActiveMissionTarget() const
{
	const FJashoreMission* ActiveMission = GetActiveMission();
	return ActiveMission ? ActiveMission->TargetLocation : FVector::ZeroVector;
}

float UJashoreMissionComponent::GetDistanceToActiveMission() const
{
	const FJashoreMission* ActiveMission = GetActiveMission();
	const AActor* OwnerActor = GetOwner();
	if (!ActiveMission || !OwnerActor)
	{
		return -1.0f;
	}
	return FVector::Dist(OwnerActor->GetActorLocation(), ActiveMission->TargetLocation);
}

bool UJashoreMissionComponent::IsAtActiveObjective() const
{
	const FJashoreMission* ActiveMission = GetActiveMission();
	const float Distance = GetDistanceToActiveMission();
	return ActiveMission && Distance >= 0.0f && Distance <= ActiveMission->CompletionRadius;
}

int32 UJashoreMissionComponent::GetCompletedMissionCount() const
{
	int32 Count = 0;
	for (const FJashoreMission& Mission : Missions)
	{
		if (Mission.bCompleted)
		{
			++Count;
		}
	}
	return Count;
}

FText UJashoreMissionComponent::GetStatusMessage() const
{
	return StatusMessage.IsEmpty()
		? FText::FromString(TEXT("Travel to the active objective and press E.")) : StatusMessage;
}
