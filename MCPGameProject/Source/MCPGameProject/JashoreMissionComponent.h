#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "JashoreMissionComponent.generated.h"

/** A single objective in the Jashore open-world prototype. */
USTRUCT(BlueprintType)
struct FJashoreMission
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Jashore")
	FName Id = NAME_None;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Jashore")
	FText Title;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Jashore")
	FText Description;

	/** Unreal units. The supplied metre coordinates are converted by the loader. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Jashore")
	FVector TargetLocation = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Jashore")
	float CompletionRadius = 1000.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Jashore")
	int32 RewardPoints = 100;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Jashore")
	bool bCompleted = false;
};

/**
 * Owns the small mission chain. The player remains free to roam; objectives
 * are completed with the Interact action when the player is inside the radius.
 */
UCLASS(ClassGroup = (Jashore), meta = (BlueprintSpawnableComponent))
class AJashoreMissionMarker;

class MCPGAMEPROJECT_API UJashoreMissionComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UJashoreMissionComponent();

	virtual void BeginPlay() override;

	UFUNCTION(BlueprintCallable, Category = "Jashore|Missions")
	bool TryInteract();

	UFUNCTION(BlueprintPure, Category = "Jashore|Missions")
	FText GetActiveMissionTitle() const;

	UFUNCTION(BlueprintPure, Category = "Jashore|Missions")
	FText GetActiveMissionDescription() const;

	UFUNCTION(BlueprintPure, Category = "Jashore|Missions")
	FVector GetActiveMissionTarget() const;

	/** Distance in Unreal units, or -1 when every mission is complete. */
	UFUNCTION(BlueprintPure, Category = "Jashore|Missions")
	float GetDistanceToActiveMission() const;

	UFUNCTION(BlueprintPure, Category = "Jashore|Missions")
	bool IsAtActiveObjective() const;

	UFUNCTION(BlueprintPure, Category = "Jashore|Missions")
	int32 GetScore() const { return Score; }

	UFUNCTION(BlueprintPure, Category = "Jashore|Missions")
	int32 GetCompletedMissionCount() const;

	UFUNCTION(BlueprintPure, Category = "Jashore|Missions")
	int32 GetTotalMissionCount() const { return Missions.Num(); }

	UFUNCTION(BlueprintPure, Category = "Jashore|Missions")
	FText GetStatusMessage() const;

protected:
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Jashore|Missions")
	TArray<FJashoreMission> Missions;

	/** Disable to use missions authored directly on this component. */
	UPROPERTY(EditAnywhere, Category = "Jashore|Missions")
	bool bLoadMissionDataFromDisk = true;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Jashore|Missions")
	int32 ActiveMissionIndex = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Jashore|Missions")
	int32 Score = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Jashore|Missions")
	FText StatusMessage;

private:
	bool LoadMissionData();
	void AddFallbackMissions();
	void AdvanceToNextMission();
	void CreateMissionMarkers();
	void UpdateMissionMarkers();
	const FJashoreMission* GetActiveMission() const;
	FJashoreMission* GetActiveMission();

	TArray<TWeakObjectPtr<AJashoreMissionMarker>> MissionMarkers;
};
