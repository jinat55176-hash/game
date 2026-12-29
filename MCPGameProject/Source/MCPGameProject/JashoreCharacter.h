#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "JashoreCharacter.generated.h"

class UCameraComponent;
class USpringArmComponent;
class UStaticMeshComponent;
class UJashoreMissionComponent;

/** Third-person player used by the Jashore open-world prototype. */
UCLASS()
class MCPGAMEPROJECT_API AJashoreCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AJashoreCharacter();

	virtual void SetupPlayerInputComponent(class UInputComponent* PlayerInputComponent) override;

	UFUNCTION(BlueprintPure, Category = "Jashore")
	UJashoreMissionComponent* GetMissionComponent() const { return MissionComponent; }

protected:
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Camera", meta = (AllowPrivateAccess = "true"))
	USpringArmComponent* CameraBoom;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Camera", meta = (AllowPrivateAccess = "true"))
	UCameraComponent* FollowCamera;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Jashore", meta = (AllowPrivateAccess = "true"))
	UJashoreMissionComponent* MissionComponent;

	/** Visible placeholder until a character mesh is assigned. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Jashore", meta = (AllowPrivateAccess = "true"))
	UStaticMeshComponent* FallbackBody;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	float WalkSpeed = 600.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	float SprintSpeed = 1000.0f;

private:
	void MoveForward(float Value);
	void MoveRight(float Value);
	void Turn(float Value);
	void LookUp(float Value);
	void StartSprint();
	void StopSprint();
	void JumpPressed();
	void JumpReleased();
	void Interact();

	bool bIsSprinting = false;
};
