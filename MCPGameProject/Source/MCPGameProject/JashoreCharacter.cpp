#include "JashoreCharacter.h"

#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "Components/InputComponent.h"
#include "Components/SpringArmComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Math/RotationMatrix.h"
#include "UObject/ConstructorHelpers.h"
#include "JashoreMissionComponent.h"

AJashoreCharacter::AJashoreCharacter()
{
	PrimaryActorTick.bCanEverTick = false;

	bUseControllerRotationYaw = false;
	GetCharacterMovement()->bOrientRotationToMovement = true;
	GetCharacterMovement()->RotationRate = FRotator(0.0f, 540.0f, 0.0f);
	GetCharacterMovement()->JumpZVelocity = 700.0f;
	GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
	GetCharacterMovement()->AirControl = 0.2f;
	GetCapsuleComponent()->InitCapsuleSize(34.0f, 90.0f);

	CameraBoom = CreateDefaultSubobject<USpringArmComponent>(TEXT("CameraBoom"));
	CameraBoom->SetupAttachment(RootComponent);
	CameraBoom->TargetArmLength = 400.0f;
	CameraBoom->bUsePawnControlRotation = true;
	CameraBoom->bDoCollisionTest = true;
	CameraBoom->SocketOffset = FVector(0.0f, 0.0f, 60.0f);

	FollowCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("FollowCamera"));
	FollowCamera->SetupAttachment(CameraBoom, USpringArmComponent::SocketName);
	FollowCamera->bUsePawnControlRotation = false;
	FollowCamera->SetFieldOfView(90.0f);
	FollowCamera->SetClipPlanes(10.0f, 3000000.0f);

	MissionComponent = CreateDefaultSubobject<UJashoreMissionComponent>(TEXT("MissionComponent"));

	FallbackBody = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("FallbackBody"));
	FallbackBody->SetupAttachment(RootComponent);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> BodyCube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (BodyCube.Succeeded())
	{
		FallbackBody->SetStaticMesh(BodyCube.Object);
	}
	FallbackBody->SetRelativeScale3D(FVector(0.68f, 0.68f, 1.8f));
	FallbackBody->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	FallbackBody->SetGenerateOverlapEvents(false);
}

void AJashoreCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	check(PlayerInputComponent);

	PlayerInputComponent->BindAxis(TEXT("MoveForward"), this, &AJashoreCharacter::MoveForward);
	PlayerInputComponent->BindAxis(TEXT("MoveRight"), this, &AJashoreCharacter::MoveRight);
	PlayerInputComponent->BindAxis(TEXT("Turn"), this, &AJashoreCharacter::Turn);
	PlayerInputComponent->BindAxis(TEXT("LookUp"), this, &AJashoreCharacter::LookUp);

	PlayerInputComponent->BindAction(TEXT("Jump"), IE_Pressed, this, &AJashoreCharacter::JumpPressed);
	PlayerInputComponent->BindAction(TEXT("Jump"), IE_Released, this, &AJashoreCharacter::JumpReleased);
	PlayerInputComponent->BindAction(TEXT("Sprint"), IE_Pressed, this, &AJashoreCharacter::StartSprint);
	PlayerInputComponent->BindAction(TEXT("Sprint"), IE_Released, this, &AJashoreCharacter::StopSprint);
	PlayerInputComponent->BindAction(TEXT("Interact"), IE_Pressed, this, &AJashoreCharacter::Interact);
}

void AJashoreCharacter::MoveForward(float Value)
{
	if (Value == 0.0f)
	{
		return;
	}
	const FRotator YawRotation(0.0f, GetControlRotation().Yaw, 0.0f);
	AddMovementInput(FRotationMatrix(YawRotation).GetUnitAxis(EAxis::X), Value);
}

void AJashoreCharacter::MoveRight(float Value)
{
	if (Value == 0.0f)
	{
		return;
	}
	const FRotator YawRotation(0.0f, GetControlRotation().Yaw, 0.0f);
	AddMovementInput(FRotationMatrix(YawRotation).GetUnitAxis(EAxis::Y), Value);
}

void AJashoreCharacter::Turn(float Value)
{
	AddControllerYawInput(Value);
}

void AJashoreCharacter::LookUp(float Value)
{
	AddControllerPitchInput(Value);
}

void AJashoreCharacter::StartSprint()
{
	bIsSprinting = true;
	if (UCharacterMovementComponent* Movement = GetCharacterMovement())
	{
		Movement->MaxWalkSpeed = SprintSpeed;
	}
}

void AJashoreCharacter::StopSprint()
{
	bIsSprinting = false;
	if (UCharacterMovementComponent* Movement = GetCharacterMovement())
	{
		Movement->MaxWalkSpeed = WalkSpeed;
	}
}

void AJashoreCharacter::JumpPressed()
{
	Jump();
}

void AJashoreCharacter::JumpReleased()
{
	StopJumping();
}

void AJashoreCharacter::Interact()
{
	if (MissionComponent)
	{
		MissionComponent->TryInteract();
	}
}
