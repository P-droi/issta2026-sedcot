#include <stdio.h>
int main(void){
    // Your code here!
    int N;
    scanf("%d",&N);
    
    printf("%d\n",(N%2 == 0)? N:2*N);
}
