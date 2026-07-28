#include <stdio.h>

int main(void){

    int A,B;
    scanf("%d %d",&A,&B);
    if(A<=5) B=0;
    else if(A<13) B/=2;
    printf("%d\n",B);
    
    return 0;
}